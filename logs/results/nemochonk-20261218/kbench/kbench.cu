// kbench.cu -- standalone timing harness for the two grouped MXFP4 expert kernels
// of the NemoChonk native engine (vendor/strata-nemochonk-cand @ 545158e).
//
//   k_mxfp4_w1_act_grouped   nc_kernels.cu:3363
//   k_mxfp4_w2_accum_grouped nc_kernels.cu:3453
//
// It builds both the shipped code (namespace ncb) and the wave-1 patched code
// (namespace ncp, /tmp/nemo-next.87wW99cn/nemocuda.patch: token-row hoist in the W1
// kernel), checks the two produce bit-identical outputs, and reports median us per
// launch over 200 timed reps after 50 warmups.
//
// The kernels and their device helpers are not re-typed: extract.py slices them
// verbatim out of the vendor tree into the three .cuh files next to this file.
//
// Shapes are the real NemoChonk ones (nc_config.hpp: expert_latent_dim 768,
// expert_hidden_dim 4096, x17 bytes per 32 weights, num_experts_per_tok 10,
// clamp_scale 16.0).
//
// Build (CPU-side only, no GPU needed, no device code is run):
//   nvcc -O3 -std=c++17 -arch=sm_89 -lineinfo kbench.cu -o /tmp/kbench
//
// Run (needs an idle GPU; the supervisor owns GPU windows):
//   /tmp/kbench                # both counts, both variants, human readable
//   /tmp/kbench --csv          # plus machine readable csv rows
//
// This file is written for the bench only; it does not touch the engine.

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cstdint>
#include <algorithm>
#include <vector>

#include <cuda_runtime.h>
#include <cuda_bf16.h>

namespace ncb {
#include "nc_grouped_common.cuh"
#include "nc_grouped_base.cuh"
}  // namespace ncb

namespace ncp {
#include "nc_grouped_common.cuh"
#include "nc_grouped_patched.cuh"
}  // namespace ncp

// The kernels the engine actually runs for VRAM-resident experts at T=1
// (nc_engine.cu:2429 sets plan.use_grouped_gpu = (T > 1), so decode takes this path).
namespace ncbat {
#include "nc_grouped_common.cuh"
#include "nc_batched_base.cuh"
}  // namespace ncbat

// ---------------------------------------------------------------- shapes / knobs
static constexpr int kLatentDim = 768;    // nc_config.hpp expert_latent_dim
static constexpr int kInterDim  = 4096;   // nc_config.hpp expert_hidden_dim
static constexpr int kTopK      = 10;     // nc_config.hpp num_experts_per_tok
static constexpr float kClamp   = 16.0f;  // nc_config.hpp clamp_scale
static constexpr int kWarmup    = 50;
static constexpr int kReps      = 200;
static constexpr int kMaxTokens = 96;     // activation rows available to the bench
static constexpr double kRooflineGBps = 455.8;  // measured DRAM roofline on this box (THEORY.md)

// 17 bytes per 32 MXFP4 weights: 16 packed bytes + 1 e8m0 scale.
static constexpr int64_t kW1BytesPerExpert =
    (int64_t)kInterDim * (kLatentDim / 2) + (int64_t)kInterDim * (kLatentDim / 32);
static constexpr int64_t kW2BytesPerExpert =
    (int64_t)kLatentDim * (kInterDim / 2) + (int64_t)kLatentDim * (kInterDim / 32);

#define CK(x) do { cudaError_t e_ = (x); if (e_ != cudaSuccess) { \
    fprintf(stderr, "CUDA error %s at %s:%d -- %s\n", cudaGetErrorName(e_), __FILE__, __LINE__, \
            cudaGetErrorString(e_)); exit(1); } } while (0)

// Deterministic LCG: identical weights on every machine and every run.
struct Lcg {
    uint64_t s;
    explicit Lcg(uint64_t seed) : s(seed) {}
    uint32_t next() { s = s * 6364136223846793005ull + 1442695040888963407ull; return (uint32_t)(s >> 33); }
};

static uint16_t f32_to_bf16_bits(float x) {
    uint32_t u;
    memcpy(&u, &x, 4);
    if ((u & 0x7FFFFFFFu) > 0x7F800000u) return (uint16_t)((u >> 16) | 64u);
    return (uint16_t)((u + ((u >> 16) & 1u) + 0x7FFFu) >> 16);
}

// ---------------------------------------------------------------- data + buffers
struct Ctx {
    int n_groups;
    int cnt;
    int n_tasks;   // n_groups * cnt token-expert pairs

    __nv_bfloat16* d_latent_in = nullptr;   // [kMaxTokens][kLatentDim]
    __nv_bfloat16* d_inter_out = nullptr;   // [n_tasks][kInterDim]
    float*         d_latent_accum = nullptr; // [kMaxTokens][kLatentDim]
    int32_t*       d_tok_ids = nullptr;     // [n_tasks]
    float*         d_weights = nullptr;     // [n_tasks]
    uint8_t*       d_w1 = nullptr;          // n_groups expert W1 packed+scales
    uint8_t*       d_w2 = nullptr;
    void*          d_groups = nullptr;      // GpuExpertGroup[n_groups], layout per variant
};

static void fill_weights(uint8_t* host, int64_t bytes, uint32_t seed) {
    Lcg r(seed);
    // 16 packed bytes then 1 e8m0 byte per 32 weights. e in [120,136] keeps every
    // scale a finite power of two in [2^-7, 2^9] so nothing overflows or denormalises.
    for (int64_t i = 0; i < bytes; i += 17) {
        for (int j = 0; j < 16; ++j) host[i + j] = (uint8_t)(r.next() & 0xFFu);
        host[i + 16] = (uint8_t)(120u + (r.next() % 17u));
    }
}

template <typename GroupT>
static void* make_groups(const Ctx& c, GroupT*) {
    std::vector<GroupT> h((size_t)c.n_groups);
    for (int g = 0; g < c.n_groups; ++g) {
        const int64_t w1_off = (int64_t)g * kW1BytesPerExpert;
        const int64_t w2_off = (int64_t)g * kW2BytesPerExpert;
        h[(size_t)g].w1_packed = c.d_w1 + w1_off;
        h[(size_t)g].w1_scale  = c.d_w1 + w1_off + (int64_t)kInterDim * (kLatentDim / 2);
        h[(size_t)g].w2_packed = c.d_w2 + w2_off;
        h[(size_t)g].w2_scale  = c.d_w2 + w2_off + (int64_t)kLatentDim * (kInterDim / 2);
        h[(size_t)g].tok_offset = g * c.cnt;
        h[(size_t)g].count = c.cnt;
    }
    void* d = nullptr;
    CK(cudaMalloc(&d, sizeof(GroupT) * (size_t)c.n_groups));
    CK(cudaMemcpy(d, h.data(), sizeof(GroupT) * (size_t)c.n_groups, cudaMemcpyHostToDevice));
    return d;
}

static void prepare(Ctx& c, int n_groups, int cnt) {
    c.n_groups = n_groups;
    c.cnt = cnt;
    c.n_tasks = n_groups * cnt;

    CK(cudaMalloc(&c.d_latent_in, sizeof(__nv_bfloat16) * kMaxTokens * kLatentDim));
    CK(cudaMalloc(&c.d_inter_out, sizeof(__nv_bfloat16) * (size_t)c.n_tasks * kInterDim));
    CK(cudaMalloc(&c.d_latent_accum, sizeof(float) * (size_t)kMaxTokens * kLatentDim));
    CK(cudaMalloc(&c.d_tok_ids, sizeof(int32_t) * (size_t)c.n_tasks));
    CK(cudaMalloc(&c.d_weights, sizeof(float) * (size_t)c.n_tasks));
    CK(cudaMalloc(&c.d_w1, kW1BytesPerExpert * (int64_t)n_groups));
    CK(cudaMalloc(&c.d_w2, kW2BytesPerExpert * (int64_t)n_groups));

    std::vector<__nv_bfloat16> act((size_t)kMaxTokens * kLatentDim);
    Lcg r(0xA5A5F00Dull);
    for (size_t i = 0; i < act.size(); ++i) {
        const float f = ((float)(r.next() % 20001u) - 10000.0f) / 10000.0f;
        uint16_t bits = f32_to_bf16_bits(f);
        memcpy(&act[i], &bits, 2);
    }
    CK(cudaMemcpy(c.d_latent_in, act.data(), sizeof(__nv_bfloat16) * act.size(), cudaMemcpyHostToDevice));

    std::vector<int32_t> toks((size_t)c.n_tasks);
    std::vector<float> wts((size_t)c.n_tasks);
    for (int g = 0; g < n_groups; ++g) {
        for (int m = 0; m < cnt; ++m) {
            const int i = g * cnt + m;
            // Distinct activation rows per token-expert pair, wrapped into kMaxTokens.
            toks[(size_t)i] = i % kMaxTokens;
            wts[(size_t)i] = 0.0625f + 0.0078125f * (float)((g + m) % 16);
        }
    }
    CK(cudaMemcpy(c.d_tok_ids, toks.data(), sizeof(int32_t) * toks.size(), cudaMemcpyHostToDevice));
    CK(cudaMemcpy(c.d_weights, wts.data(), sizeof(float) * wts.size(), cudaMemcpyHostToDevice));

    CK(cudaMemset(c.d_inter_out, 0, sizeof(__nv_bfloat16) * (size_t)c.n_tasks * kInterDim));
    CK(cudaMemset(c.d_latent_accum, 0, sizeof(float) * (size_t)kMaxTokens * kLatentDim));

    const int64_t w1_total = kW1BytesPerExpert * (int64_t)n_groups;
    const int64_t w2_total = kW2BytesPerExpert * (int64_t)n_groups;
    std::vector<uint8_t> h1((size_t)w1_total), h2((size_t)w2_total);
    fill_weights(h1.data(), w1_total, 0x1234u);
    fill_weights(h2.data(), w2_total, 0x9ABCu);
    CK(cudaMemcpy(c.d_w1, h1.data(), (size_t)w1_total, cudaMemcpyHostToDevice));
    CK(cudaMemcpy(c.d_w2, h2.data(), (size_t)w2_total, cudaMemcpyHostToDevice));
}

static void release(Ctx& c) {
    for (void* p : {(void*)c.d_latent_in, (void*)c.d_inter_out, (void*)c.d_latent_accum,
                    (void*)c.d_tok_ids, (void*)c.d_weights, (void*)c.d_w1, (void*)c.d_w2}) {
        if (p) CK(cudaFree(p));
    }
    c = Ctx{};
}

// ---------------------------------------------------------------- launches
// Grid/block follow the shipped host wrappers:
//   nc_mxfp4_w1_act_grouped  nc_kernels.cu:3538  -> ((inter_dim+15)/16, n_groups), 128
//   nc_mxfp4_w2_accum_grouped (via nc_mxfp4_experts_gpu_grouped, nc_kernels.cu:4030)
//                                                -> ((latent_dim+3)/4, n_groups), 128
static void launch_w1_base(const Ctx& c) {
    dim3 g((kInterDim + 15) / 16, c.n_groups);
    ncb::k_mxfp4_w1_act_grouped<<<g, 128>>>(c.d_latent_in, (const ncb::GpuExpertGroup*)c.d_groups,
                                           c.d_tok_ids, c.d_inter_out, kInterDim, kLatentDim,
                                           kClamp, 1.0f / kClamp);
}
static void launch_w1_patched(const Ctx& c) {
    dim3 g((kInterDim + 15) / 16, c.n_groups);
    ncp::k_mxfp4_w1_act_grouped<<<g, 128>>>(c.d_latent_in, (const ncp::GpuExpertGroup*)c.d_groups,
                                           c.d_tok_ids, c.d_inter_out, kInterDim, kLatentDim,
                                           kClamp, 1.0f / kClamp);
}
static void launch_w2_base(const Ctx& c) {
    dim3 g((kLatentDim + 3) / 4, c.n_groups);
    ncb::k_mxfp4_w2_accum_grouped<<<g, 128>>>(c.d_inter_out, (const ncb::GpuExpertGroup*)c.d_groups,
                                             c.d_tok_ids, c.d_weights, c.d_latent_accum,
                                             kLatentDim, kInterDim);
}
static void launch_w2_patched(const Ctx& c) {
    dim3 g((kLatentDim + 3) / 4, c.n_groups);
    ncp::k_mxfp4_w2_accum_grouped<<<g, 128>>>(c.d_inter_out, (const ncp::GpuExpertGroup*)c.d_groups,
                                             c.d_tok_ids, c.d_weights, c.d_latent_accum,
                                             kLatentDim, kInterDim);
}

// ---------------------------------------------------------------- timing
struct Stat { double median_us, min_us, p10_us, p90_us; };

static Stat timed(void (*launch)(const Ctx&), const Ctx& c) {
    cudaEvent_t e0, e1;
    CK(cudaEventCreate(&e0));
    CK(cudaEventCreate(&e1));
    for (int i = 0; i < kWarmup; ++i) launch(c);
    CK(cudaDeviceSynchronize());
    std::vector<float> ms((size_t)kReps);
    for (int i = 0; i < kReps; ++i) {
        CK(cudaEventRecord(e0));
        launch(c);
        CK(cudaEventRecord(e1));
        CK(cudaEventSynchronize(e1));
        CK(cudaEventElapsedTime(&ms[(size_t)i], e0, e1));
    }
    CK(cudaEventDestroy(e0));
    CK(cudaEventDestroy(e1));
    std::vector<float> s = ms;
    std::sort(s.begin(), s.end());
    Stat st;
    st.median_us = 1000.0 * (double)s[kReps / 2];
    st.min_us = 1000.0 * (double)s.front();
    st.p10_us = 1000.0 * (double)s[kReps / 10];
    st.p90_us = 1000.0 * (double)s[(kReps * 9) / 10];
    return st;
}

static int run_case(int cnt, bool csv) {
    Ctx c;
    prepare(c, kTopK, cnt);
    // One group array per variant: same field layout, different struct type per namespace.
    void* groups_ncb = make_groups(c, (ncb::GpuExpertGroup*)nullptr);
    void* groups_ncp = make_groups(c, (ncp::GpuExpertGroup*)nullptr);

    const int64_t w1_bytes = kW1BytesPerExpert * (int64_t)kTopK;
    const int64_t w2_bytes = kW2BytesPerExpert * (int64_t)kTopK;
    const size_t out_elems = (size_t)c.n_tasks * kInterDim;
    const size_t acc_elems = (size_t)kMaxTokens * kLatentDim;

    std::vector<__nv_bfloat16> out_a(out_elems), out_b(out_elems);
    std::vector<float> acc_a(acc_elems), acc_b(acc_elems);

    // --- correctness: base vs patched, byte for byte
    c.d_groups = groups_ncb;
    CK(cudaMemset(c.d_inter_out, 0, sizeof(__nv_bfloat16) * out_elems));
    CK(cudaMemset(c.d_latent_accum, 0, sizeof(float) * acc_elems));
    launch_w1_base(c);
    launch_w2_base(c);
    CK(cudaDeviceSynchronize());
    CK(cudaMemcpy(out_a.data(), c.d_inter_out, sizeof(__nv_bfloat16) * out_elems, cudaMemcpyDeviceToHost));
    CK(cudaMemcpy(acc_a.data(), c.d_latent_accum, sizeof(float) * acc_elems, cudaMemcpyDeviceToHost));

    c.d_groups = groups_ncp;
    CK(cudaMemset(c.d_inter_out, 0, sizeof(__nv_bfloat16) * out_elems));
    CK(cudaMemset(c.d_latent_accum, 0, sizeof(float) * acc_elems));
    launch_w1_patched(c);
    launch_w2_patched(c);
    CK(cudaDeviceSynchronize());
    CK(cudaMemcpy(out_b.data(), c.d_inter_out, sizeof(__nv_bfloat16) * out_elems, cudaMemcpyDeviceToHost));
    CK(cudaMemcpy(acc_b.data(), c.d_latent_accum, sizeof(float) * acc_elems, cudaMemcpyDeviceToHost));

    const bool w1_equal = memcmp(out_a.data(), out_b.data(), sizeof(__nv_bfloat16) * out_elems) == 0;
    const bool w2_equal = memcmp(acc_a.data(), acc_b.data(), sizeof(float) * acc_elems) == 0;

    // --- timing
    c.d_groups = groups_ncb;
    Stat w1_b = timed(launch_w1_base, c);
    Stat w2_b = timed(launch_w2_base, c);
    c.d_groups = groups_ncp;
    Stat w1_p = timed(launch_w1_patched, c);
    Stat w2_p = timed(launch_w2_patched, c);

    printf("\n== n_groups=%d cnt=%d  (%d token-expert pairs, latent %d, inter %d)\n",
           kTopK, cnt, c.n_tasks, kLatentDim, kInterDim);
    printf("   bitwise: W1 inter_out %s   W2 latent_accum %s\n",
           w1_equal ? "IDENTICAL" : "*** DIFFERS ***", w2_equal ? "IDENTICAL" : "*** DIFFERS ***");
    printf("   %-24s %10s %10s %10s %10s %10s\n", "kernel.variant", "median_us", "min_us", "p10_us", "p90_us", "GB/s");
    auto row = [&](const char* name, const Stat& s, double bytes) {
        printf("   %-24s %10.2f %10.2f %10.2f %10.2f %10.1f\n", name, s.median_us, s.min_us,
               s.p10_us, s.p90_us, bytes / (s.median_us * 1e-6) / 1e9);
        if (csv) printf("kbench,%d,%s,%.3f,%.3f,%.3f,%.3f,%.1f\n", cnt, name, s.median_us,
                        s.min_us, s.p10_us, s.p90_us, bytes / (s.median_us * 1e-6) / 1e9);
    };
    row("w1_act_grouped/patched", w1_p, (double)w1_bytes);
    row("w1_act_grouped/base", w1_b, (double)w1_bytes);
    row("w2_accum_grouped/base", w2_b, (double)w2_bytes);
    row("w2_accum_grouped/patched", w2_p, (double)w2_bytes);
    printf("   delta W1 median: %+.2f us (%+.1f%%)\n", w1_p.median_us - w1_b.median_us,
           100.0 * (w1_p.median_us - w1_b.median_us) / w1_b.median_us);

    CK(cudaFree(groups_ncb));
    CK(cudaFree(groups_ncp));
    release(c);
    return (w1_equal && w2_equal) ? 0 : 2;
}


// ---------------------------------------------------------------- batched (T=1) path
// k_mxfp4_w1_act_batched / k_mxfp4_w2_accum_batched take flat per-task pointer arrays:
//   nc_mxfp4_experts_gpu_batched  nc_kernels.cu:3342  -> grids as launched by the host wrapper
struct BatchedPtrs {
    const uint8_t** d_w1 = nullptr;
    const uint8_t** d_s1 = nullptr;
    const uint8_t** d_w2 = nullptr;
    const uint8_t** d_s2 = nullptr;
    void* d_hold = nullptr;   // host copy of all four pointer arrays, uploaded in one go
};

static BatchedPtrs make_batched_ptrs(const Ctx& c, int n_tasks) {
    BatchedPtrs b;
    const size_t per = sizeof(uint8_t*) * (size_t)n_tasks;
    CK(cudaMalloc(&b.d_hold, per * 4));
    uint8_t* base = (uint8_t*)b.d_hold;
    b.d_w1 = (const uint8_t**)base;
    b.d_s1 = (const uint8_t**)(base + per);
    b.d_w2 = (const uint8_t**)(base + per * 2);
    b.d_s2 = (const uint8_t**)(base + per * 3);
    std::vector<uint8_t*> host((size_t)n_tasks * 4);
    for (int t = 0; t < n_tasks; ++t) {
        const int64_t w1_off = (int64_t)t * kW1BytesPerExpert;   // one expert per task here
        const int64_t w2_off = (int64_t)t * kW2BytesPerExpert;
        host[(size_t)t] = c.d_w1 + w1_off;
        host[(size_t)n_tasks + t] = c.d_w1 + w1_off + (int64_t)kInterDim * (kLatentDim / 2);
        host[(size_t)n_tasks * 2 + t] = c.d_w2 + w2_off;
        host[(size_t)n_tasks * 3 + t] = c.d_w2 + w2_off + (int64_t)kLatentDim * (kInterDim / 2);
    }
    CK(cudaMemcpy(b.d_hold, host.data(), per * 4, cudaMemcpyHostToDevice));
    return b;
}

static void launch_w1_batched(const Ctx& c, const BatchedPtrs& b, int n_tasks) {
    dim3 g((kInterDim + 15) / 16, n_tasks);
    ncbat::k_mxfp4_w1_act_batched<<<g, 128>>>(
        c.d_latent_in, b.d_w1, b.d_s1, c.d_tok_ids, c.d_inter_out,
        kInterDim, kLatentDim, kClamp, 1.0f / kClamp);
}
static void launch_w2_batched(const Ctx& c, const BatchedPtrs& b, int n_tasks) {
    dim3 g((kLatentDim + 3) / 4, n_tasks);
    ncbat::k_mxfp4_w2_accum_batched<<<g, 128>>>(
        c.d_inter_out, b.d_w2, b.d_s2, c.d_tok_ids, c.d_weights, c.d_latent_accum,
        kLatentDim, kInterDim);
}

// Small trampolines so `timed()` can take a plain function pointer.
static Ctx* g_ctx = nullptr;
static BatchedPtrs* g_bp = nullptr;
static int g_ntasks = 0;
static void trampoline_w1_batched(const Ctx&) { launch_w1_batched(*g_ctx, *g_bp, g_ntasks); }
static void trampoline_w2_batched(const Ctx&) { launch_w2_batched(*g_ctx, *g_bp, g_ntasks); }

static void run_batched_case(bool csv) {
    Ctx c;
    prepare(c, kTopK, 1);          // kTopK experts, one token: the T=1 setup_side shape
    g_ctx = &c;
    const int n_tasks = kTopK;     // up to 10 resident experts per layer, one token each
    BatchedPtrs b = make_batched_ptrs(c, n_tasks);
    g_bp = &b;
    g_ntasks = n_tasks;

    // At T=1 every task reads the SAME token row (that is what the engine's packet holds), so
    // overwrite the distinct ids prepare() wrote.
    {
        std::vector<int32_t> same((size_t)n_tasks, 0);
        CK(cudaMemcpy(c.d_tok_ids, same.data(), sizeof(int32_t) * same.size(), cudaMemcpyHostToDevice));
    }
    CK(cudaMemset(c.d_latent_accum, 0, sizeof(float) * (size_t)kMaxTokens * kLatentDim));
    CK(cudaMemset(c.d_inter_out, 0, sizeof(__nv_bfloat16) * (size_t)c.n_tasks * kInterDim));

    Stat w1 = timed(trampoline_w1_batched, c);
    Stat w2 = timed(trampoline_w2_batched, c);

    const double w1_bytes = (double)kW1BytesPerExpert * n_tasks;
    const double w2_bytes = (double)kW2BytesPerExpert * n_tasks;
    auto show = [&](const char* name, const Stat& s, double bytes) {
        const double gbps = bytes / (s.median_us * 1e-6) / 1e9;
        printf("   %-28s %10.2f %10.2f %9.1f %9.1f%%\n", name, s.median_us, s.min_us, gbps,
               100.0 * gbps / kRooflineGBps);
        if (csv)
            printf("kbench,1,%s,%.3f,%.3f,%.3f,%.3f,%.1f,%.1f\n", name, s.median_us, s.min_us,
                   s.p10_us, s.p90_us, gbps, 100.0 * gbps / kRooflineGBps);
    };
    printf("\n== T=1 batched path: %d resident expert tasks, 1 token, latent %d, inter %d\n",
           n_tasks, kLatentDim, kInterDim);
    printf("   %-28s %10s %10s %9s %10s\n", "kernel", "median_us", "min_us", "GB/s", "% roofline");
    show("w1_act_batched", w1, w1_bytes);
    show("w2_accum_batched", w2, w2_bytes);
    printf("   roofline for the pair: %.1f us; measured %.1f us; %.1f%% of 455.8 GB/s\n",
           (w1_bytes + w2_bytes) / kRooflineGBps * 1e6, w1.median_us + w2.median_us,
           100.0 * (w1_bytes + w2_bytes) / ((w1.median_us + w2.median_us) * 1e-6) / 1e9 / kRooflineGBps);

    CK(cudaFree((void*)b.d_hold));
    release(c);
    g_ctx = nullptr;
    g_bp = nullptr;
}

int main(int argc, char** argv) {
    bool csv = false;
    for (int i = 1; i < argc; ++i) {
        if (!strcmp(argv[i], "--csv")) csv = true;
        else { fprintf(stderr, "usage: %s [--csv]\n", argv[0]); return 1; }
    }
    int dev = 0;
    CK(cudaGetDevice(&dev));
    cudaDeviceProp prop{};
    CK(cudaGetDeviceProperties(&prop, dev));
    printf("kbench: %s sm_%d%d, %d SMs, %d-bit DRAM (measured roofline on this box: 455.8 GB/s)\n",
           prop.name, prop.major, prop.minor, prop.multiProcessorCount, prop.memoryBusWidth);
    printf("kernel source: vendor/strata-nemochonk-cand/engine/src/nemochonk/nc_kernels.cu "
           "(grouped 3363/3453, batched 3274/3309), helpers sliced by extract.py\n");
    printf("weights: W1 %lld B/expert, W2 %lld B/expert, %d experts\n",
           (long long)kW1BytesPerExpert, (long long)kW2BytesPerExpert, kTopK);
    printf("protocol: %d warmup launches then %d cudaEvent-timed reps, median reported\n", kWarmup, kReps);

    int rc = 0;
    rc |= run_case(1, csv);   // single-token decode: 10 groups of 1
    rc |= run_case(8, csv);   // grouped batch: 10 groups of 8 (80 token-expert pairs)
    run_batched_case(csv);    // the kernels T=1 decode actually uses (nc_engine.cu:2429)
    printf("\n%s\n", rc == 0 ? "PASS: variants bitwise identical for both cnt values"
                             : "FAIL: a variant differs; do not promote");
    return rc;
}
