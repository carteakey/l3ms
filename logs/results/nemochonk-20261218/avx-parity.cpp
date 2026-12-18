// engine test: logs/results/nemochonk-20261218/avx-parity.cpp
//
// Standalone CPU-only, GPU-free exact-parity test + microbenchmark for the NemoChonk MXFP4 AVX2
// expert kernels. It calls the three internal AVX2 hooks directly:
//
//   nc_mxfp4_dot_f32_avx2_impl          single row dot   (packed_row, scale_row, x, K)
//   nc_mxfp4_gemv_4rows_avx2_impl       four rows        (packed_base, packed_stride,
//                                                         scale_base, scale_stride, x, K, out4)
//   nc_mxfp4_row_multi_tok_avx2_impl    one row, N tokens (packed_row, scale_row, x_ptrs, cnt, K, out_m)
//
// and compares two weight layouts for the *same* weights:
//
//   CONVERTED : nc_dq::convert_mxfp4_blk_to_ocp() output -> 16 B nibble packs + 1 B E8M0 scales,
//               passed with a non-null `scale` pointer (what the engine does after gguf_read_one_expert).
//   RAW GGUF  : untouched 17 B MXFP4 blocks (1 B scale + 16 B nibbles), signalled by a **nullptr
//               scale pointer**; the row stride is then 17 * K / 32 bytes and, for the 4-row GEMV,
//               `packed_stride = 17 * K / 32` with an unused `scale_stride`.
//
// The RAW convention above is the contract this test pins: the parity rows fail loudly if the kernel
// decodes the in-block scale layout differently. Both paths must be **bitwise** identical (identical
// instruction sequence, identical accumulation order); a scalar dequant reference additionally guards
// against "both paths agree and both are wrong".
//
// Build + run (no CUDA, no model file, no GPU):
//
//   g++ -std=c++17 -O3 -mavx2 -mfma -mf16c
//       logs/results/nemochonk-20261218/avx-parity.cpp
//       vendor/strata-nemochonk-cand/engine/src/nemochonk/nc_cpu_mxfp4_avx2.cpp
//       -I vendor/strata-nemochonk-cand/engine/src/nemochonk
//       -I vendor/strata-nemochonk-cand/engine/include
//       -I vendor/strata-nemochonk-cand/engine
//       -o /tmp/nemo-next.87wW99cn/avx-parity
//   /tmp/nemo-next.87wW99cn/avx-parity            # parity + bench, exit 0 = all parity rows passed
//   /tmp/nemo-next.87wW99cn/avx-parity --iters 2000
//
// Exit codes: 0 all parity checks bitwise-equal, 1 any mismatch, 2 bad usage.

#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <random>
#include <string>
#include <vector>

// The three hooks are declared in nc_cpu_mxfp4.hpp behind this gate; define it so the test consumes
// the exact production signatures instead of a private copy that could drift.
#define NC_HAVE_AVX2_TU 1
#include "nc_cpu_mxfp4.hpp"

namespace {

using namespace strata::nemochonk;

constexpr int kMaxTok = 8;  // nc_mxfp4_row_multi_tok_avx2_impl keeps acc[8]

int g_checks = 0;
int g_fail = 0;
volatile float g_sink = 0.0f;  // defeats dead-code elimination in the bench loops

inline uint32_t fbits(float f) noexcept {
    uint32_t u = 0;
    std::memcpy(&u, &f, sizeof(u));
    return u;
}

inline bool bweq(float a, float b) noexcept { return fbits(a) == fbits(b); }

void report(bool ok, const char* what, const std::string& detail) {
    ++g_checks;
    if (!ok) ++g_fail;
    std::printf("  [%s] %-46s %s\n", ok ? "PASS" : "FAIL", what, detail.c_str());
}

// Local CPUID probe. Deliberately NOT nc_cpu_has_avx2(): that lives in nc_cpu_mxfp4.cpp, and pulling
// that TU in would drag the thread pool, the GGUF reader and src/quant into the link. This test links
// against nc_cpu_mxfp4_avx2.cpp alone.
bool local_avx2_ok() noexcept {
#if defined(__GNUC__) || defined(__clang__)
    __builtin_cpu_init();
    return __builtin_cpu_supports("avx2") && __builtin_cpu_supports("fma");
#else
    return false;
#endif
}

// ---------------------------------------------------------------- fixtures

enum class ScaleMode { Mixed, ZeroScaleBlocks, Extremes };
enum class XMode { Random, AllZero, MixedSigns };

// E2M1 magnitude table: nibble magnitude 0..7 -> 0, 0.5, 1, 1.5, 2, 3, 4, 6
inline double e2m1_mag(int mag) noexcept {
    static const double k[8] = {0.0, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 6.0};
    return k[mag & 7];
}

struct Fixture {
    int K = 0;
    int rows = 0;
    int nb = 0;                 // K / 32 blocks per row
    std::vector<uint8_t> raw;   // rows * nb * 17, untouched GGUF MXFP4 blocks
    std::vector<uint8_t> packed;// rows * K/2, convert_mxfp4_blk_to_ocp output
    std::vector<uint8_t> scale; // rows * nb,  convert_mxfp4_blk_to_ocp output
    bool reference_ok = true;   // scalar value check meaningful for this fixture
};

uint8_t pick_e8m0(std::mt19937& rng, ScaleMode mode, int block) noexcept {
    switch (mode) {
        case ScaleMode::Mixed:
            // 118..136 keeps 0.5*2^(e-127) inside 2^-10..2^9, so float dots stay finite and the
            // scalar reference is a meaningful magnitude check.
            return static_cast<uint8_t>(118 + (rng() % 19));
        case ScaleMode::ZeroScaleBlocks:
            // Exercises the `if (e == 0) continue;` fast path: roughly half the blocks vanish.
            if ((block & 1) == 0) return 0;
            return static_cast<uint8_t>(118 + (rng() % 19));
        case ScaleMode::Extremes:
            // Legit 8-bit exponents at both ends (0 is reserved for the zero-block skip and 255 is
            // +inf as a scale, so those are deliberately excluded). Bitwise-only: products underflow
            // or overflow float here, so the scalar reference is not asserted for this fixture.
            {
                static const uint8_t kE[4] = {1, 2, 253, 254};
                return kE[block & 3];
            }
    }
    return 127;
}

Fixture make_fixture(int K, int rows, ScaleMode smode, uint32_t seed) {
    Fixture f;
    f.K = K;
    f.rows = rows;
    f.nb = K / 32;
    f.raw.assign(static_cast<size_t>(rows) * f.nb * 17, 0);
    f.packed.assign(static_cast<size_t>(rows) * (K / 2), 0);
    f.scale.assign(static_cast<size_t>(rows) * f.nb, 0);
    f.reference_ok = (smode != ScaleMode::Extremes);

    std::mt19937 rng(seed);
    for (int r = 0; r < rows; ++r) {
        for (int b = 0; b < f.nb; ++b) {
            uint8_t* blk = f.raw.data() + (static_cast<size_t>(r) * f.nb + b) * 17;
            blk[0] = pick_e8m0(rng, smode, b);
            if (b == 0 && r == 0) {
                // Guarantee every one of the 16 nibble codes (sign bit + all magnitudes) appears.
                for (int j = 0; j < 16; ++j) blk[1 + j] = static_cast<uint8_t>((j << 4) | (15 - j));
            } else {
                for (int j = 0; j < 16; ++j) blk[1 + j] = static_cast<uint8_t>(rng() & 0xFF);
            }
        }
    }
    nc_dq::convert_mxfp4_blk_to_ocp(f.raw.data(), f.packed.data(), f.scale.data(),
                                    static_cast<int64_t>(rows), static_cast<int64_t>(K));
    return f;
}

std::vector<float> make_x(int K, XMode mode, uint32_t seed) {
    std::mt19937 rng(seed);
    std::uniform_real_distribution<float> u(-3.0f, 3.0f);
    std::vector<float> x(static_cast<size_t>(K), 0.0f);
    for (int i = 0; i < K; ++i) {
        switch (mode) {
            case XMode::AllZero:
                x[static_cast<size_t>(i)] = 0.0f;
                break;
            case XMode::MixedSigns:
                x[static_cast<size_t>(i)] = ((i & 1) ? -1.0f : 1.0f) * (1.0f + static_cast<float>(i % 7));
                break;
            case XMode::Random:
                // Mixed signs plus exact zeros on every 7th lane.
                x[static_cast<size_t>(i)] = ((i % 7) == 3) ? 0.0f : u(rng);
                break;
        }
    }
    return x;
}

// Float dequant + double accumulation straight from the raw blocks: the independent truth.
//
// Raw GGUF MXFP4 block = 1 B E8M0 scale + 16 B nibbles, laid out llama.cpp-style:
//   weight[j]      = low  nibble of byte j        (j = 0..15)
//   weight[j + 16] = high nibble of byte j        (j = 0..15)
// That split is exactly why nc_dq::convert_mxfp4_blk_to_ocp() is a real interleave and not a copy:
//   converted[j'] = (w[2j'] & 0xF) | ((w[2j'+1] & 0xF) << 4)
// which is the ordering the AVX2 kernels consume (low nibble -> lane 2j', high -> lane 2j'+1).
double ref_dot(const uint8_t* raw_row, const float* x, int K) noexcept {
    const int nb = K / 32;
    double acc = 0.0;
    for (int b = 0; b < nb; ++b) {
        const uint8_t* blk = raw_row + static_cast<size_t>(b) * 17;
        const uint8_t e = blk[0];
        if (e == 0) continue;
        const double s = std::ldexp(1.0, static_cast<int>(e) - 127);  // OCP MXFP4: e2m1 (0..6) * 2^(e-127)
        for (int j = 0; j < 32; ++j) {
            const uint8_t byte = blk[1 + (j & 15)];
            const uint8_t nib = (j < 16) ? static_cast<uint8_t>(byte & 0x0F)
                                         : static_cast<uint8_t>(byte >> 4);
            const double v = e2m1_mag(nib & 7) * ((nib & 0x8) ? -1.0 : 1.0);
            acc += s * v * static_cast<double>(x[b * 32 + j]);
        }
    }
    return acc;
}

// Same truth expressed through the converted layout: proves the fixture's conversion is the inverse
// of the kernels' assumed lane order. Used as a one-shot self-check, not per row.
double ref_dot_converted(const uint8_t* packed_row, const uint8_t* scale_row, const float* x,
                         int K) noexcept {
    const int nb = K / 32;
    double acc = 0.0;
    for (int b = 0; b < nb; ++b) {
        const uint8_t e = scale_row[b];
        if (e == 0) continue;
        const double s = std::ldexp(1.0, static_cast<int>(e) - 127);  // OCP MXFP4: e2m1 (0..6) * 2^(e-127)
        const uint8_t* pb = packed_row + static_cast<size_t>(b) * 16;
        for (int j = 0; j < 16; ++j) {
            const uint8_t lo = static_cast<uint8_t>(pb[j] & 0x0F);
            const uint8_t hi = static_cast<uint8_t>(pb[j] >> 4);
            acc += s * e2m1_mag(lo & 7) * ((lo & 0x8) ? -1.0 : 1.0) * static_cast<double>(x[b * 32 + 2 * j]);
            acc += s * e2m1_mag(hi & 7) * ((hi & 0x8) ? -1.0 : 1.0) * static_cast<double>(x[b * 32 + 2 * j + 1]);
        }
    }
    return acc;
}

bool close_enough(float got, double ref) noexcept {
    // Kernel accumulates in float; allow float rounding but nothing structural.
    const double g = static_cast<double>(got);
    const double tol = 1e-4 * std::max(1.0, std::fabs(ref));
    return std::fabs(g - ref) <= tol;
}

std::string hex_pair(float a, float b) {
    char buf[96];
    std::snprintf(buf, sizeof(buf), "got 0x%08x want 0x%08x (%+.9g vs %+.9g)",
                  fbits(a), fbits(b), static_cast<double>(a), static_cast<double>(b));
    return std::string(buf);
}

// ------------------------------------------------------------------ parity

void parity_dot(const Fixture& f, const std::vector<float>& x, const char* xtag) {
    for (int r = 0; r < f.rows; ++r) {
        const uint8_t* raw_row = f.raw.data() + static_cast<size_t>(r) * f.nb * 17;
        const uint8_t* cpack = f.packed.data() + static_cast<size_t>(r) * (f.K / 2);
        const uint8_t* cscale = f.scale.data() + static_cast<size_t>(r) * f.nb;
        const float conv = nc_mxfp4_dot_f32_avx2_impl(cpack, cscale, x.data(), f.K);
        const float raw = nc_mxfp4_dot_f32_avx2_impl(raw_row, nullptr, x.data(), f.K);
        char label[160];
        std::snprintf(label, sizeof(label), "dot K=%d row=%d x=%s", f.K, r, xtag);
        report(bweq(conv, raw), label, hex_pair(raw, conv));
        if (f.reference_ok) {
            const double ref = ref_dot(raw_row, x.data(), f.K);
            std::snprintf(label, sizeof(label), "dot vs scalar ref K=%d row=%d x=%s", f.K, r, xtag);
            char detail[96];
            std::snprintf(detail, sizeof(detail), "raw %+.9g ref %+.9g", static_cast<double>(raw), ref);
            report(close_enough(raw, ref), label, detail);
        }
    }
}

void parity_gemv4(const Fixture& f, const std::vector<float>& x, const char* xtag) {
    float conv[4] = {0, 0, 0, 0};
    float raw[4] = {0, 0, 0, 0};
    nc_mxfp4_gemv_4rows_avx2_impl(f.packed.data(), static_cast<size_t>(f.K / 2),
                                  f.scale.data(), static_cast<size_t>(f.nb),
                                  x.data(), f.K, conv);
    // RAW: nullptr scales, 17 B per block of stride.
    nc_mxfp4_gemv_4rows_avx2_impl(f.raw.data(), static_cast<size_t>(f.nb) * 17,
                                  nullptr, 0,
                                  x.data(), f.K, raw);
    for (int r = 0; r < 4; ++r) {
        char label[160];
        std::snprintf(label, sizeof(label), "gemv4 K=%d row=%d x=%s", f.K, r, xtag);
        report(bweq(conv[r], raw[r]), label, hex_pair(raw[r], conv[r]));
        if (f.reference_ok) {
            const double ref = ref_dot(f.raw.data() + static_cast<size_t>(r) * f.nb * 17,
                                       x.data(), f.K);
            std::snprintf(label, sizeof(label), "gemv4 vs scalar ref K=%d row=%d x=%s", f.K, r, xtag);
            char detail[96];
            std::snprintf(detail, sizeof(detail), "raw %+.9g ref %+.9g", static_cast<double>(raw[r]), ref);
            report(close_enough(raw[r], ref), label, detail);
        }
    }
}

void parity_multi_tok(const Fixture& f, int cnt, const std::vector<std::vector<float>>& xs,
                      const char* xtag) {
    const float* ptrs[kMaxTok];
    for (int m = 0; m < cnt; ++m) ptrs[m] = xs[static_cast<size_t>(m)].data();
    std::vector<float> conv(static_cast<size_t>(cnt), 0.0f);
    std::vector<float> raw(static_cast<size_t>(cnt), 0.0f);

    const uint8_t* cpack = f.packed.data();
    const uint8_t* cscale = f.scale.data();
    nc_mxfp4_row_multi_tok_avx2_impl(cpack, cscale, ptrs, cnt, f.K, conv.data());
    nc_mxfp4_row_multi_tok_avx2_impl(f.raw.data(), nullptr, ptrs, cnt, f.K, raw.data());
    for (int m = 0; m < cnt; ++m) {
        char label[160];
        std::snprintf(label, sizeof(label), "multi_tok K=%d cnt=%d tok=%d x=%s", f.K, cnt, m, xtag);
        report(bweq(conv[static_cast<size_t>(m)], raw[static_cast<size_t>(m)]), label,
               hex_pair(raw[static_cast<size_t>(m)], conv[static_cast<size_t>(m)]));
        if (f.reference_ok) {
            const double ref = ref_dot(f.raw.data(), xs[static_cast<size_t>(m)].data(), f.K);
            std::snprintf(label, sizeof(label), "multi_tok vs ref K=%d cnt=%d tok=%d x=%s",
                          f.K, cnt, m, xtag);
            char detail[96];
            std::snprintf(detail, sizeof(detail), "raw %+.9g ref %+.9g",
                          static_cast<double>(raw[static_cast<size_t>(m)]), ref);
            report(close_enough(raw[static_cast<size_t>(m)], ref), label, detail);
        }
    }
}

// Fixture self-check: the raw-layout truth and the converted-layout truth must be the same number.
// If this ever fails, the conversion in the fixture (or the kernels' assumed lane order) moved, and
// every parity row below is meaningless - so it runs once per fixture before any kernel call.
void self_check_layout(const Fixture& f, const std::vector<float>& x, const char* tag) {
    for (int r = 0; r < f.rows; ++r) {
        const uint8_t* raw_row = f.raw.data() + static_cast<size_t>(r) * f.nb * 17;
        const uint8_t* cpack = f.packed.data() + static_cast<size_t>(r) * (f.K / 2);
        const uint8_t* cscale = f.scale.data() + static_cast<size_t>(r) * f.nb;
        const double a = ref_dot(raw_row, x.data(), f.K);
        const double b = ref_dot_converted(cpack, cscale, x.data(), f.K);
        char label[160];
        std::snprintf(label, sizeof(label), "fixture lane order K=%d row=%d %s", f.K, r, tag);
        char detail[128];
        std::snprintf(detail, sizeof(detail), "raw-ref %+.9g converted-ref %+.9g", a, b);
        report(std::fabs(a - b) <= 1e-9 * std::max(1.0, std::fabs(a)), label, detail);
    }
}

// -------------------------------------------------------------------- bench

template <typename Fn>
double bench_ns(Fn&& fn, int iters) {
    const int warm = iters / 8 + 1;
    float acc = 0.0f;
    for (int i = 0; i < warm; ++i) acc += fn(i);
    g_sink = acc;
    const auto t0 = std::chrono::steady_clock::now();
    acc = 0.0f;
    for (int i = 0; i < iters; ++i) acc += fn(i);
    const auto t1 = std::chrono::steady_clock::now();
    g_sink = acc;
    const double ns = std::chrono::duration<double, std::nano>(t1 - t0).count();
    return ns / static_cast<double>(iters);
}

void bench(int K, int iters) {
    const int nb = K / 32;
    const int rows = 4;
    Fixture f = make_fixture(K, rows, ScaleMode::Mixed, 0xC0FFEEu);
    const std::vector<float> x = make_x(K, XMode::Random, 0xBEEFu);
    std::vector<std::vector<float>> xs(static_cast<size_t>(kMaxTok), x);
    for (int m = 0; m < kMaxTok; ++m)
        xs[static_cast<size_t>(m)] = make_x(K, XMode::Random, 0x1000u + static_cast<uint32_t>(m));
    const float* ptrs[kMaxTok];
    for (int m = 0; m < kMaxTok; ++m) ptrs[m] = xs[static_cast<size_t>(m)].data();

    // Weight bytes touched per call (identical in both layouts): 17 B per 32 weights = K*17/32.
    const double wbytes = static_cast<double>(K) * 17.0 / 32.0;

    std::printf("\n### microbench K=%d, %d iters/call, weight bytes/call = %.1f B\n\n",
                K, iters, wbytes);
    std::printf("| call | converted ns | raw ns | raw speedup | converted GiB/s | raw GiB/s |\n");
    std::printf("|---|---|---|---|---|---|\n");

    auto line = [&](const char* name, double conv_ns, double raw_ns, double bytes) {
        const double gib = bytes / 1073741824.0;
        const double cg = conv_ns > 0 ? gib / (conv_ns * 1e-9) : 0.0;
        const double rg = raw_ns > 0 ? gib / (raw_ns * 1e-9) : 0.0;
        std::printf("| %s | %.1f | %.1f | %.3fx | %.3f | %.3f |\n",
                    name, conv_ns, raw_ns, conv_ns > 0 ? raw_ns / conv_ns : 0.0, cg, rg);
    };

    {
        const double c = bench_ns([&](int i) {
            return nc_mxfp4_dot_f32_avx2_impl(f.packed.data(), f.scale.data(), x.data(), K)
                   + 0.0f * static_cast<float>(i);
        }, iters);
        const double r = bench_ns([&](int i) {
            return nc_mxfp4_dot_f32_avx2_impl(f.raw.data(), nullptr, x.data(), K)
                   + 0.0f * static_cast<float>(i);
        }, iters);
        line("dot (1 row)", c, r, wbytes);
    }
    {
        float out4[4];
        const double c = bench_ns([&](int) {
            nc_mxfp4_gemv_4rows_avx2_impl(f.packed.data(), static_cast<size_t>(K / 2),
                                         f.scale.data(), static_cast<size_t>(nb),
                                         x.data(), K, out4);
            return out4[0];
        }, iters);
        const double r = bench_ns([&](int) {
            nc_mxfp4_gemv_4rows_avx2_impl(f.raw.data(), static_cast<size_t>(nb) * 17,
                                         nullptr, 0, x.data(), K, out4);
            return out4[0];
        }, iters);
        line("gemv 4 rows", c, r, wbytes * 4.0);
    }
    for (int cnt : {1, 8}) {
        std::vector<float> out(static_cast<size_t>(cnt), 0.0f);
        const double c = bench_ns([&](int) {
            nc_mxfp4_row_multi_tok_avx2_impl(f.packed.data(), f.scale.data(), ptrs, cnt, K, out.data());
            return out[0];
        }, iters);
        const double r = bench_ns([&](int) {
            nc_mxfp4_row_multi_tok_avx2_impl(f.raw.data(), nullptr, ptrs, cnt, K, out.data());
            return out[0];
        }, iters);
        char name[64];
        std::snprintf(name, sizeof(name), "multi_tok (1 row, %d tok)", cnt);
        line(name, c, r, wbytes);
    }
}

void usage(const char* argv0) {
    std::printf("usage: %s [--iters N] [--no-bench]\n", argv0);
    std::printf("  default iters = 20000 for K=768, 8000 for K=4096\n");
}

}  // namespace

int main(int argc, char** argv) {
    int iters = 0;  // 0 = per-K default
    bool do_bench = true;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        if (a == "--no-bench") {
            do_bench = false;
        } else if (a == "--iters" && i + 1 < argc) {
            iters = std::atoi(argv[++i]);
            if (iters <= 0) {
                usage(argv[0]);
                return 2;
            }
        } else if (a == "-h" || a == "--help") {
            usage(argv[0]);
            return 0;
        } else {
            usage(argv[0]);
            return 2;
        }
    }

    std::printf("# NemoChonk MXFP4 AVX2 parity + microbench (CPU only, no GPU)\n");
    std::printf("# host: avx2+fma %s (local CPUID probe; kernels were compiled with -mavx2 -mfma -mf16c)\n",
                local_avx2_ok() ? "yes" : "NO - results below are the scalar #else stub, not a real test");
    std::printf("# raw layout under test: 17 B blocks (1 B E8M0 + 16 B nibbles), scale ptr = nullptr,"
                " 4-row packed_stride = 17*K/32\n");
    std::printf("# bitwise equality is enforced between converted and raw; a scalar dequant is the"
                " independent value check.\n");

    for (int K : {768, 4096}) {
        std::printf("\n## K=%d\n\n", K);
        for (ScaleMode sm : {ScaleMode::Mixed, ScaleMode::ZeroScaleBlocks, ScaleMode::Extremes}) {
            const char* stag = (sm == ScaleMode::Mixed)          ? "mixed-scales"
                               : (sm == ScaleMode::ZeroScaleBlocks) ? "zero-scale-blocks"
                                                                   : "extreme-scales";
            for (XMode xm : {XMode::Random, XMode::AllZero, XMode::MixedSigns}) {
                const char* xtag = (xm == XMode::Random)     ? "random"
                                   : (xm == XMode::AllZero)   ? "zeros"
                                                             : "mixed-signs";
                Fixture f = make_fixture(K, 4, sm, 0x5EEDu + static_cast<uint32_t>(K));
                const std::vector<float> x = make_x(K, xm, 0xABCDu + static_cast<uint32_t>(K));
                char tag[96];
                std::snprintf(tag, sizeof(tag), "%s/%s", stag, xtag);
                std::printf("\n### scales=%s x=%s\n", stag, xtag);
                self_check_layout(f, x, tag);
                parity_dot(f, x, tag);
                parity_gemv4(f, x, tag);
                std::vector<std::vector<float>> xs;
                xs.reserve(kMaxTok);
                for (int m = 0; m < kMaxTok; ++m)
                    xs.push_back(make_x(K, xm, 0x77u + static_cast<uint32_t>(m) + static_cast<uint32_t>(K)));
                for (int cnt : {1, 3, kMaxTok}) parity_multi_tok(f, cnt, xs, tag);
            }
        }
    }

    std::printf("\n## result: %d checks, %d failed\n", g_checks, g_fail);

    if (do_bench) {
        bench(768, iters > 0 ? iters : 20000);
        bench(4096, iters > 0 ? iters : 8000);
    }

    std::printf("\n%s\n", g_fail == 0 ? "PARITY OK (bitwise equal on every row)"
                                      : "PARITY FAILED (see the rows above)");
    return g_fail == 0 ? 0 : 1;
}
