// CPU-only microbench for the NemoChonk cold-expert pool: one decode layer's job, as the engine
// issues it, repeated over 28 sequential layers.
//
// Shape per layer (vendor/strata-nemochonk-cand, nc_engine.cu:2861 start_groups_async,
// nc_engine.cu:3009 wait_groups_async, nc_cpu_mxfp4.cpp run_single_range):
//   T=1 token, 1..4 non-resident experts, each expert W1 768x4096 + clamped-relu2 + W2 4096x768,
//   raw GGUF MXFP4 rows (NC_RAW_MMAP_EXPERTS=1 layout: 17 B per 32 weights, UE8M0 in byte 0, so
//   both scale pointers are null), activation x as f32 (the engine hands CpuExpertGroup a float*
//   latent, nc_cpu_mxfp4.hpp:49-57).
//
// Reports per-layer median/p90 microseconds split into dispatch / wake / compute+join. "wake" needs
// the pool's opt-in probe (NC_CPU_PROBE=1); without it the column prints as "-".
//
// Build (from vendor/strata-nemochonk-cand):
//   g++ -O2 -std=gnu++20 -mavx2 -mfma -mf16c -DNC_HAVE_AVX2_TU=1 -DSTRATA_SK_X86_TIERS=1 \
//       -I engine/src/nemochonk -I engine/include -I engine -I engine/src/quant \
//       <this file> engine/src/nemochonk/nc_cpu_mxfp4.cpp \
//       engine/src/nemochonk/nc_cpu_mxfp4_avx2.cpp engine/src/nemochonk/nc_sk_dispatch.cpp \
//       engine/src/quant/sk_codecs_base.cpp engine/src/quant/x86/sk_codecs_avx2.cpp \
//       -o poolbench -pthread
#include "nc_cpu_mxfp4.hpp"

#include <algorithm>
#include <numeric>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <random>
#include <string>
#include <thread>
#include <vector>

using namespace strata::nemochonk;
using Clock = std::chrono::steady_clock;

static double us_since(Clock::time_point t0) {
    return std::chrono::duration<double, std::micro>(Clock::now() - t0).count();
}

static void fill_raw(std::vector<uint8_t>& buf, std::mt19937& rng) {
    for (auto& b : buf) b = static_cast<uint8_t>(rng() & 0xFF);
    // Plausible UE8M0 scale per 32-weight block: byte 0 of each 17-byte block.
    for (size_t i = 0; i < buf.size(); i += 17) buf[i] = static_cast<uint8_t>(120 + (rng() % 8));
}

struct Stats {
    std::vector<double> dispatch, wake, body;
    static void row(const char* name, std::vector<double> v) {
        if (v.empty()) return;
        std::sort(v.begin(), v.end());
        const double med = v[v.size() / 2];
        const double p90 = v[std::min(v.size() - 1, (size_t)(v.size() * 0.9))];
        const double sum = std::accumulate(v.begin(), v.end(), 0.0);
        std::printf("  %-10s median %8.1f us  p90 %8.1f us  mean %8.1f us  n=%zu\n",
                    name, med, p90, sum / v.size(), v.size());
    }
};

int main(int argc, char** argv) {
    int threads = 6, experts = 3, layers = 28, warm = 6, reps = 24;
    double gap_us = 0.0;
    bool cold_ddr5 = false, stages = false;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        auto next = [&]() { return std::atoi(argv[++i]); };
        if (a == "--threads") threads = next();
        else if (a == "--experts") experts = next();
        else if (a == "--layers") layers = next();
        else if (a == "--warm") warm = next();
        else if (a == "--reps") reps = next();
        else if (a == "--gap-us") gap_us = std::atof(argv[++i]);
        else if (a == "--cold-ddr5") cold_ddr5 = true;
        else if (a == "--stages") stages = true;
        else { std::fprintf(stderr, "unknown arg %s\n", a.c_str()); return 2; }
    }
    experts = std::clamp(experts, 1, 4);

    // Real expert geometry: 4096x768 W1 and 768x4096 W2, MXFP4 raw = 17 B / 32 weights.
    const int HL = 768, HI = 4096;
    const size_t w1_row = (size_t)(HL / 32) * 17;   // 408 B
    const size_t w2_row = (size_t)(HI / 32) * 17;   // 2176 B
    const size_t w1_bytes = (size_t)HI * w1_row;    // 1,671,168 B
    const size_t w2_bytes = (size_t)HL * w2_row;    // 1,671,168 B
    const size_t per_expert = w1_bytes + w2_bytes;  // 3.19 MiB

    // --cold-ddr5: 12 distinct experts per layer, only `experts` of them in flight at a time, and the
    // window rotates every rep. 28 x 12 x 3.34 MB = 1.12 GiB, so no rep can be served from the 20 MB
    // L3 and the stream is a real DDR5 read. Without the flag the pool is layers x experts.
    const int pool_experts = cold_ddr5 ? 12 : experts;
    std::mt19937 rng(20261218);
    std::vector<uint8_t> pool((size_t)layers * pool_experts * per_expert);
    std::printf("pool %.1f MiB (%d layers x %d experts x %.2f MiB)%s, %.1f%% of the 5.84 GiB "
                "VRAM-resident set\n",
                pool.size() / 1048576.0, layers, pool_experts, per_expert / 1048576.0,
                cold_ddr5 ? " [cold-ddr5, window rotates]" : "",
                100.0 * pool.size() / (5.84 * 1073741824.0));
    fill_raw(pool, rng);                              // one pass: pages are resident from here on

    std::vector<float> latent((size_t)HL);
    std::normal_distribution<float> nd(0.0f, 0.25f);
    for (auto& v : latent) v = nd(rng);
    std::vector<float> out((size_t)HL, 0.0f);

    CpuMxfp4Pool cpu(threads);
#ifdef NC_CPU_PROBE_API
    cpu.set_probe(true);
#endif
    std::printf("threads=%d experts/layer=%d gap_us=%.0f isa=%s\n", cpu.num_threads(), experts,
                gap_us, active_mxfp4_cpu_isa());

    std::vector<CpuExpertGroup> groups((size_t)experts);
    int window = 0;
    auto build = [&](int layer) {
        for (int e = 0; e < experts; ++e) {
            const int slot = (window + e) % pool_experts;
            const uint8_t* base = pool.data() + ((size_t)layer * pool_experts + slot) * per_expert;
            CpuExpertGroup g;
            g.fmt = ExpertFmt::MXFP4;
            g.w1_packed = base;
            g.w1_scale = nullptr;          // raw GGUF rows
            g.w2_packed = base + w1_bytes;
            g.w2_scale = nullptr;
            g.count = 1;
            g.token_idx[0] = 0;
            g.weight[0] = 1.0f;
            groups[(size_t)e] = g;
        }
    };

    if (stages) {
        // Which stage is slower on DDR5? Call the same 4-row kernel the pool uses, once over a full
        // W1 bank (4096 rows x 408 B) and once over a full W2 bank (768 rows x 2176 B).
        const int w1_rows = HI, w2_rows = HL;
        for (const bool is_w1 : {true, false}) {
            const int rows = is_w1 ? w1_rows : w2_rows;
            const size_t stride = is_w1 ? w1_row : w2_row;
            const uint8_t* bank = pool.data() + (is_w1 ? 0 : w1_bytes);
            double best = 1e30;
            for (int pass = 0; pass < 5; ++pass) {
                float sink = 0.0f;
                const auto t0 = Clock::now();
                for (int r = 0; r + 4 <= rows; r += 4) {
                    float out4[4];
                    nc_mxfp4_gemv_4rows_avx2_impl(bank + (size_t)r * stride, stride, nullptr, 0,
                                                  latent.data(), is_w1 ? HL : HI, out4);
                    sink += out4[0] + out4[1] + out4[2] + out4[3];
                }
                const double us = us_since(t0);
                if (us < best) best = us;
                if (sink == 12345.0f) std::printf(" ");
            }
            const double gib = (double)rows * (double)stride / 1073741824.0;
            std::printf("  stage %s: %d rows x %zu B = %.1f MiB, best %.0f us, %.1f GiB/s single thread\n",
                        is_w1 ? "w1 (4096x768) " : "w2 (768x4096) ", rows, stride, gib * 1024.0,
                        best, gib / (best * 1e-6));
        }
    }

    Stats st;
    auto layer_once = [&](bool measure) {
        auto t0 = Clock::now();
        cpu.start_groups_async(groups.data(), experts, latent.data(), out.data(), 1, HL, HI, 16.0f);
        const double dispatch = us_since(t0);
        cpu.wait_groups_async();
        const double total = us_since(t0);
        if (!measure) return;
        st.dispatch.push_back(dispatch);
#ifdef NC_CPU_PROBE_API
        const CpuPoolProbe p = cpu.take_probe();
        if (p.valid) {
            st.wake.push_back(p.first_arrive_us);
            st.body.push_back(total - dispatch - p.first_arrive_us);
        } else
#endif
        {
            st.body.push_back(total - dispatch);
        }
    };

    for (int i = 0; i < warm * layers; ++i) { build(i % layers); layer_once(false); }
    for (int r = 0; r < reps; ++r) {
        window = (window + experts) % pool_experts;
        for (int layer = 0; layer < layers; ++layer) {
            build(layer);
            layer_once(true);
            if (gap_us > 0.0) {
                const auto until = Clock::now() + std::chrono::microseconds((long)gap_us);
                while (Clock::now() < until) std::this_thread::yield();
            }
        }
    }

    const size_t n = st.dispatch.size();
    double total = 0.0;
    for (size_t i = 0; i < n; ++i) total += st.dispatch[i] + st.body[i] + (st.wake.empty() ? 0.0 : st.wake[i]);
    const double per_layer = total / (double)n;
    std::printf("\nper-layer over %zu samples (%.1f GiB/s effective at %.2f MiB/layer):\n", n,
                ((double)experts * (double)per_expert * (double)n) / (total * 1e-6) / 1073741824.0,
                experts * per_expert / 1048576.0);
    Stats::row("dispatch", st.dispatch);
    Stats::row("wake", st.wake);
    Stats::row("compute+join", st.body);
    std::printf("  %-10s median %8.1f us  ->  x28 layers = %6.2f ms/token (dispatch+body+wake)\n",
                "total", per_layer, per_layer * 28.0 / 1000.0);

    // Bitwise fingerprint of the accumulated output: the after-change binary must print the same
    // value as the before-change binary for the same arguments.
    uint64_t hash = 1469598103934665603ull;
    const uint8_t* raw = reinterpret_cast<const uint8_t*>(out.data());
    for (size_t i = 0; i < out.size() * sizeof(float); ++i) {
        hash ^= raw[i];
        hash *= 1099511628211ull;
    }
    std::printf("  output fnv1a %016llx over %zu f32 (%s)\n",
                (unsigned long long)hash, out.size(), argv[0]);
    return 0;
}
