// kbench_q8.cu -- Q8_0 GEMV microbench for the two heaviest NemoChonk decode shapes.
//
//   GDP fused q,k,v,gate,decay,beta   N = 18528, K = 3072   (4.25 ms of the 10.02 ms budget)
//   LM head                           N = 262144, K = 3072  (1.88 ms)
//
// Nothing is re-typed. The shipped translation units are included into namespaces, so this
// file times exactly the kernel the engine launches (`k_kquant_gemv<Q8_0,1,2,bf16,4>`, selected
// by `launch_kquant_gemv_t` for M == 1 and N >= 1024, nc_kquant_kernels.cu:1848-1856) and builds
// the activation image with the shipped `nc_quant_bf16_to_act_img` (nc_kernels.cuh:153).
//
// Build (CPU-side only, no GPU needed; the .cu sources are pulled in by path, so the include
// paths and -lcublas are what the engine's own build uses):
//
//   nc=vendor/strata-nemochonk-cand
//   nvcc -O3 -std=c++17 -arch=sm_89 --use_fast_math --expt-relaxed-constexpr \
//        -DNC_HAVE_AVX2_TU=1 -DSTRATA_SK_X86_TIERS=1 \
//        -I "$nc/engine/src/nemochonk" -I "$nc/engine/include" -I "$nc/engine" \
//        -I "$nc/engine/src/quant" \
//        logs/results/nemochonk-20261218/kbench/kbench_q8.cu \
//        "$nc/build/libnemochonk_core.a" -lcublas -lcudart -o /tmp/kbench_q8
//
// Run (idle GPU):
//
//   /tmp/kbench_q8            # both shapes, median/min us, GB/s and % of the 455.8 GB/s roofline
//
// Byte accounting per launch (Q8_0 = 34 B per 32 weights): N * K / 32 * 34 = N * K * 1.0625.

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cstdint>
#include <algorithm>
#include <vector>

#include <cuda_runtime.h>
#include <cuda_bf16.h>

// Declarations first, at global scope, so the `#pragma once` guards make the copies below inert.
#include "nc_kernels.cuh"
#include "nc_iq_tables.hpp"
#include "strata/kernels/dp4a.hpp"

// No kernel is re-typed here.  The bench calls the engine's own Q8_0 entry point
// (`nc_kquant_linear`, nc_kquant_kernels.cu:2065) which at M == 1 and N >= 1024 dispatches to
// `k_kquant_gemv<Q8_0,1,2,bf16,4>` (launch_kquant_gemv_t, nc_kquant_kernels.cu:1848-1856), and it
// builds the activation image with `nc_quant_bf16_to_act_img` (nc_kernels.cu).  Both come from
// libnemochonk_core.a, so the timed path is exactly the shipped one.

namespace eng = strata::nemochonk;

static constexpr double kRooflineGBps = 455.8;  // measured on this box (THEORY.md)
static constexpr int kWarmup = 20;
static constexpr int kReps = 100;

#define CK(x) do { cudaError_t e_ = (x); if (e_ != cudaSuccess) { \
    fprintf(stderr, "CUDA error %s at %s:%d -- %s\n", cudaGetErrorName(e_), __FILE__, __LINE__, \
            cudaGetErrorString(e_)); exit(1); } } while (0)

struct Lcg {
    uint64_t s;
    explicit Lcg(uint64_t seed) : s(seed) {}
    uint32_t next() { s = s * 6364136223846793005ull + 1442695040888963407ull; return (uint32_t)(s >> 33); }
};

static void bench(int N, int K, const char* label) {
    const int64_t w_bytes = (int64_t)N * (int64_t)K * 34 / 32;
    const int64_t act_bytes = (int64_t)eng::nc_act_img_dsz(K) + (int64_t)eng::nc_act_img_col_bytes(K);

    uint8_t* d_w = nullptr;
    uint8_t* d_act = nullptr;
    __nv_bfloat16* d_x = nullptr;
    __nv_bfloat16* d_c = nullptr;
    CK(cudaMalloc(&d_w, (size_t)w_bytes));
    CK(cudaMalloc(&d_act, (size_t)act_bytes));
    CK(cudaMalloc(&d_x, sizeof(__nv_bfloat16) * (size_t)K));
    CK(cudaMalloc(&d_c, sizeof(__nv_bfloat16) * (size_t)N));

    // Deterministic weights: Q8_0 blocks are 2 B f16 scale + 32 int8, and a live scale keeps the
    // dots in a sane range (2^-6 .. 2^0) so the checksum is meaningful.
    std::vector<uint8_t> h_w((size_t)w_bytes);
    Lcg r(0xC0FFEEull);
    for (int64_t nb = 0; nb < (int64_t)N * (K / 32); ++nb) {
        uint8_t* blk = h_w.data() + nb * 34;
        const float d = 1.0f / 64.0f;
        __half h = __float2half(d);
        std::memcpy(blk, &h, 2);
        for (int j = 0; j < 32; ++j) blk[2 + j] = (uint8_t)((int)(r.next() % 255u) - 127);
    }
    CK(cudaMemcpy(d_w, h_w.data(), (size_t)w_bytes, cudaMemcpyHostToDevice));

    std::vector<__nv_bfloat16> h_x((size_t)K);
    for (int i = 0; i < K; ++i) {
        const float f = ((float)(r.next() % 20001u) - 10000.0f) / 10000.0f;
        h_x[(size_t)i] = __float2bfloat16(f);
    }
    CK(cudaMemcpy(d_x, h_x.data(), sizeof(__nv_bfloat16) * (size_t)K, cudaMemcpyHostToDevice));
    CK(cudaMemset(d_c, 0, sizeof(__nv_bfloat16) * (size_t)N));

    // Exactly what the engine builds before a Q8_0 GEMV at T = 1 (nc_engine.cu:2374/4758 path).
    strata::nemochonk::nc_quant_bf16_to_act_img(d_x, d_act, 1, K, (cudaStream_t)0);
    CK(cudaDeviceSynchronize());

    eng::NcLinearWeight W;
    W.qtype = eng::NcQuantType::Q8_0;
    W.raw = d_w;
    W.N = N;
    W.K = K;

    const int blocks = (N + 7) / 8;      // launch_kquant_gemv_t, M == 1, N >= 1024

    // cublas handle is unused on the M == 1 Q8_0 path, and no scratch is needed there either.
    auto launch = [&] {
        eng::nc_kquant_linear(nullptr, d_x, d_act, W, d_c, 1, nullptr, nullptr, (cudaStream_t)0, 0);
    };

    for (int i = 0; i < kWarmup; ++i) launch();
    CK(cudaDeviceSynchronize());

    cudaEvent_t e0, e1;
    CK(cudaEventCreate(&e0));
    CK(cudaEventCreate(&e1));
    std::vector<float> ms((size_t)kReps);
    for (int i = 0; i < kReps; ++i) {
        CK(cudaEventRecord(e0));
        launch();
        CK(cudaEventRecord(e1));
        CK(cudaEventSynchronize(e1));
        CK(cudaEventElapsedTime(&ms[(size_t)i], e0, e1));
    }
    CK(cudaEventDestroy(e0));
    CK(cudaEventDestroy(e1));
    std::vector<float> sorted = ms;
    std::sort(sorted.begin(), sorted.end());
    const double med_us = 1000.0 * sorted[kReps / 2];
    const double min_us = 1000.0 * sorted.front();
    const double gbps = (double)w_bytes / (med_us * 1e-6) / 1e9;

    // Sanity: finite, non-zero output (a wrong act-image layout shows up as all-zero here).
    std::vector<__nv_bfloat16> h_c(64);
    CK(cudaMemcpy(h_c.data(), d_c, sizeof(__nv_bfloat16) * h_c.size(), cudaMemcpyDeviceToHost));
    double checksum = 0.0;
    bool finite = true;
    for (auto v : h_c) {
        const float f = __bfloat162float(v);
        if (!(f == f) || f > 1e30f || f < -1e30f) finite = false;
        checksum += f;
    }

    printf("\n== %s  (N=%d, K=%d, Q8_0, M=1, grid %d x 128)\n", label, N, K, blocks);
    printf("   weights %.1f MB   median %.1f us   min %.1f us   %.1f GB/s (%.1f%% of %.1f)\n",
           (double)w_bytes / 1e6, med_us, min_us, gbps, 100.0 * gbps / kRooflineGBps, kRooflineGBps);
    printf("   roofline %.1f us, i.e. %.1f us of headroom at 455.8 GB/s\n",
           (double)w_bytes / kRooflineGBps * 1e6, med_us - (double)w_bytes / kRooflineGBps * 1e6);
    printf("   output checksum %.4f over first 64 rows (%s)\n", checksum,
           finite ? "finite" : "NONFINITE -- act image or weights wrong");

    CK(cudaFree(d_w));
    CK(cudaFree(d_act));
    CK(cudaFree(d_x));
    CK(cudaFree(d_c));
}

int main() {
    int dev = 0;
    CK(cudaGetDevice(&dev));
    cudaDeviceProp prop{};
    CK(cudaGetDeviceProperties(&prop, dev));
    printf("kbench_q8: %s sm_%d%d, %d SMs\n", prop.name, prop.major, prop.minor, prop.multiProcessorCount);
    printf("kernel: k_kquant_gemv<Q8_0,1,2,bf16,4> (nc_kquant_kernels.cu:1201), launched as the engine does\n");
    printf("protocol: %d warmup then %d cudaEvent-timed reps, median reported\n", kWarmup, kReps);
    bench(18528, 3072, "GDP fused q,k,v,gate,decay,beta");
    bench(262144, 3072, "LM head");
    return 0;
}
