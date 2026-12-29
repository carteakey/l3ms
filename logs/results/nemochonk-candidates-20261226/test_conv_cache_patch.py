#!/usr/bin/env python3
"""Offline verification tests for conv-cache-ckpt-retention.patch."""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
PATCH = HERE / "conv-cache-ckpt-retention.patch"
REPO_ROOT = HERE.parents[2]


def _resolve_snap_ncx() -> Path:
    for rel in (
        Path("vendor/strata-ncx-0244/engine/src/nemochonk/ncx"),
        Path("vendor/adastrata-integration/engine/src/nemochonk/ncx"),
        Path(".local/ns-inputs/ncx-0244/engine/src/nemochonk/ncx"),
    ):
        cand = REPO_ROOT / rel
        if cand.is_dir():
            return cand
    return REPO_ROOT / "vendor/strata-ncx-0244/engine/src/nemochonk/ncx"


SNAP_NCX = _resolve_snap_ncx()


def extract_function(src: str, signature_prefix: str) -> str:
    idx = src.find(signature_prefix)
    if idx < 0:
        raise AssertionError(f"Could not find {signature_prefix!r}")
    brace_start = src.find("{", idx)
    if brace_start < 0:
        raise AssertionError(f"Could not find opening brace for {signature_prefix!r}")
    depth = 0
    for pos in range(brace_start, len(src)):
        ch = src[pos]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return src[idx : pos + 1]
    raise AssertionError(f"Unbalanced braces for {signature_prefix!r}")


class TestConvCachePatch(unittest.TestCase):
    def test_patch_exists_and_is_sanitized(self) -> None:
        self.assertTrue(PATCH.is_file(), f"Missing patch: {PATCH}")
        text = PATCH.read_text(encoding="utf-8")
        diff_files = re.findall(r"^diff --git a/(\S+) b/(\S+)$", text, flags=re.MULTILINE)
        self.assertEqual(
            diff_files,
            [
                ("engine/src/nemochonk/ncx/ncx_main.cu", "engine/src/nemochonk/ncx/ncx_main.cu"),
                ("engine/src/nemochonk/ncx/ncx_serve.inc", "engine/src/nemochonk/ncx/ncx_serve.inc"),
            ],
        )
        # Ensure deferred MTP-ring skip is NOT in this isolated patch.
        self.assertNotIn("ncx_park_restore", text)
        for forbidden in ("/home/", "/Users/", "ts.net", "BEGIN PRIVATE KEY"):
            self.assertNotIn(forbidden, text)

    def test_patch_applies_and_reverses_cleanly(self) -> None:
        self.assertTrue(SNAP_NCX.is_dir(), f"Missing snapshot source: {SNAP_NCX}")
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "engine" / "src" / "nemochonk" / "ncx"
            dst.mkdir(parents=True)
            for name in ("ncx_main.cu", "ncx_serve.inc"):
                shutil.copy2(SNAP_NCX / name, dst / name)

            bad_patch = Path(tmp) / "bad.patch"
            bad_patch.write_text(
                PATCH.read_text(encoding="utf-8").replace(
                    "int conv_cache_mib_arg = -1", "int DOES_NOT_EXIST = -1"
                ),
                encoding="utf-8",
            )
            bad_res = subprocess.run(
                ["git", "apply", "--check", str(bad_patch)],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(bad_res.returncode, 0, "Corrupted patch unexpectedly passed")

            for cmd in (
                ["git", "apply", "--check", str(PATCH)],
                ["patch", "--dry-run", "-p1", "-d", tmp, "-i", str(PATCH)],
                ["git", "apply", str(PATCH)],
                ["git", "apply", "--reverse", "--check", str(PATCH)],
            ):
                res = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True)
                self.assertEqual(res.returncode, 0, f"{cmd} failed: {res.stderr}")

            main_after = (dst / "ncx_main.cu").read_text(encoding="utf-8")
            self.assertIn(
                'else if (a == "--conversation-cache-ckpts") conv_cache_ckpts_arg = std::max(0, std::atoi(nx().c_str()));',
                main_after,
            )
            serve_after = (dst / "ncx_serve.inc").read_text(encoding="utf-8")
            self.assertIn(
                'conversation_cache_mib=%d conversation_cache_slots=%d\\n"',
                serve_after,
            )
            # Confirm ncx_park_restore() is byte-for-byte unchanged.
            orig_serve = (SNAP_NCX / "ncx_serve.inc").read_text(encoding="utf-8")
            self.assertEqual(
                extract_function(orig_serve, "static bool ncx_park_restore("),
                extract_function(serve_after, "static bool ncx_park_restore("),
            )

    def test_extracted_cpp_functions_with_gcc(self) -> None:
        self.assertTrue(SNAP_NCX.is_dir(), f"Missing snapshot source: {SNAP_NCX}")
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "engine" / "src" / "nemochonk" / "ncx"
            dst.mkdir(parents=True)
            for name in ("ncx_main.cu", "ncx_serve.inc"):
                shutil.copy2(SNAP_NCX / name, dst / name)
            orig_serve = (dst / "ncx_serve.inc").read_text(encoding="utf-8")
            subprocess.run(["git", "apply", str(PATCH)], cwd=tmp, check=True)
            serve = (dst / "ncx_serve.inc").read_text(encoding="utf-8")

            fn_imgs_prefix = extract_function(serve, "static bool ncx_imgs_prefix_match(")
            fn_imgs_live = extract_function(serve, "static bool ncx_imgs_match_live(")
            fn_ckpt_bytes = extract_function(serve, "static size_t ncx_ckpt_layer_bytes(")
            fn_ckpt_save = extract_function(serve, "static void ncx_ckpt_save(")
            fn_ckpt_restore = extract_function(serve, "static void ncx_ckpt_restore(")
            fn_lcp = extract_function(serve, "static size_t ncx_lcp(")
            fn_dsa_bytes = extract_function(serve, "static size_t ncx_dsa_kv_layer_bytes(")
            fn_mtp_bytes = extract_function(serve, "static size_t ncx_mtp_ring_bytes(")
            fn_sel = extract_function(serve, "static std::vector<size_t> ncx_select_park_ckpts(")
            fn_need = extract_function(serve, "static size_t ncx_park_need_bytes(")
            fn_save = extract_function(serve, "static void ncx_park_save(")
            fn_restore = extract_function(serve, "static bool ncx_park_restore(")

            fn_need_orig = extract_function(orig_serve, "static size_t ncx_park_need_bytes(").replace(
                "static size_t ncx_park_need_bytes(", "static size_t ncx_park_need_bytes_orig(", 1
            )
            fn_save_orig = extract_function(orig_serve, "static void ncx_park_save(").replace(
                "static void ncx_park_save(", "static void ncx_park_save_orig(", 1
            )

            harness = f"""
#include <algorithm>
#include <cassert>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>

static constexpr int H = 3072;
static constexpr int ATT_HD = 256;
static constexpr int IDX_HD = 128;
static constexpr int GDP_HEADS = 24;
static constexpr int GDP_V = 64;
static constexpr int GDP_QK = 128;
static constexpr int DQ = 24 * 128;
static constexpr int DK = 24 * 3 * 128;
static constexpr int DV = 24 * 3 * 64;

enum NcKvType {{ Q8_0 = 1 }};
static inline size_t nc_kv_row_bytes(int, NcKvType) {{ return 272; }}

enum cudaMemcpyKind {{ cudaMemcpyHostToDevice = 1, cudaMemcpyDeviceToHost = 2 }};
using cudaStream_t = void*;
static int g_h2d_calls = 0;
static size_t g_h2d_bytes = 0;
static uint8_t g_dummy_buf[16];

static inline int cudaMemcpyAsync(void*, const void*, size_t n, cudaMemcpyKind kind, cudaStream_t) {{
    if (kind == cudaMemcpyHostToDevice) {{ ++g_h2d_calls; g_h2d_bytes += n; }}
    return 0;
}}
static inline int cudaStreamSynchronize(cudaStream_t) {{ return 0; }}
#define CK(x) do {{ (void)(x); }} while (0)

struct GdpStub {{ void *q_conv = g_dummy_buf, *k_conv = g_dummy_buf, *v_conv = g_dummy_buf, *ssm = g_dummy_buf; }};
struct DsaStub {{ void *kc = g_dummy_buf, *vc = g_dummy_buf, *ikc = g_dummy_buf; }};
struct LayerStub {{ int mixer = 0; GdpStub gdp; DsaStub dsa; }};
struct MtpStub {{
    bool loaded = true;
    int mpos = 0, mpos_lo = 0, ring_max_written = 0, W_mtp = 8192;
    uint8_t* kc_i8 = g_dummy_buf;
    uint8_t* vc_i8 = g_dummy_buf;
    float* ks_f32 = reinterpret_cast<float*>(g_dummy_buf);
    float* vs_f32 = reinterpret_cast<float*>(g_dummy_buf);
    uint16_t* h_prev = reinterpret_cast<uint16_t*>(g_dummy_buf);
    void reset_ring(int p0 = 0) {{ mpos = p0; mpos_lo = p0; ring_max_written = p0; }}
}};
struct Engine {{
    std::vector<LayerStub> L;
    MtpStub mtp;
    NcKvType kv_type = Q8_0;
    int pos = 0;
    bool kv_elastic = false;
    cudaStream_t st = nullptr;
    void reset() {{ pos = 0; }}
    bool ensure_kv_for(int) {{ return true; }}
    void kv_ensure(int) {{}}
}};

struct NcxImgSig {{ uint64_t hash = 0; uint64_t bytes = 0; int n_tokens = 0; }};
struct NcxCkpt {{
    std::vector<int> toks;
    std::vector<uint8_t> blob;
    std::vector<NcxImgSig> imgs;
    uint64_t used = 0;
    bool mtp_ok = false;
    std::vector<uint16_t> hprev;
}};
struct NcxParkedConv {{
    std::vector<int> toks;
    std::vector<NcxImgSig> imgs;
    std::vector<NcxCkpt> ckpts;
    std::vector<uint8_t> dsa_kv;
    std::vector<uint8_t> mtp_ring;
    int saved_len = 0;
    int prompt_len = 0;
    int mtp_mpos = 0, mtp_mpos_lo = 0, mtp_ring_max = 0, mtp_w = 0;
    uint64_t used = 0;
    size_t total_bytes() const {{
        size_t bytes = dsa_kv.size() + mtp_ring.size() + toks.size() * sizeof(int);
        for (const auto& c : ckpts) bytes += c.blob.size() + c.hprev.size() * 2 + c.toks.size() * sizeof(int);
        return bytes;
    }}
}};

{fn_imgs_prefix}
{fn_imgs_live}
{fn_ckpt_bytes}
{fn_ckpt_save}
{fn_ckpt_restore}
{fn_lcp}
{fn_dsa_bytes}
{fn_mtp_bytes}
{fn_sel}
{fn_need}
{fn_save}
{fn_restore}
{fn_need_orig}
{fn_save_orig}

static Engine make_engine() {{
    Engine e;
    for (int i = 0; i < 32; ++i) {{ LayerStub l; l.mixer = 1; e.L.push_back(l); }}
    for (int i = 0; i < 8; ++i) {{ LayerStub l; l.mixer = 2; e.L.push_back(l); }}
    return e;
}}

static std::vector<int> make_tokens(int n, bool trailing_think = false, int salt = 0) {{
    std::vector<int> v(static_cast<size_t>(n));
    for (int i = 0; i < n; ++i) v[static_cast<size_t>(i)] = 100 + (i * 7 + salt) % 50000;
    if (trailing_think && n >= 2) {{
        v[static_cast<size_t>(n - 2)] = 34;
        v[static_cast<size_t>(n - 1)] = 35;
    }}
    return v;
}}

static NcxCkpt mk_ckpt(const std::vector<int>& live, int n, const std::vector<NcxImgSig>& imgs,
                       bool mtp_ok = true, bool with_blob = true, int salt = 0) {{
    NcxCkpt c;
    c.toks.assign(live.begin(), live.begin() + std::min<int>(n, (int)live.size()));
    if (salt != 0 && !c.toks.empty()) c.toks.back() ^= salt;
    c.imgs = imgs;
    if (with_blob) c.blob.resize(ncx_ckpt_layer_bytes() * 32, 0);
    c.mtp_ok = mtp_ok;
    if (mtp_ok) c.hprev.resize(H, 0);
    return c;
}}

static int best_reused(const std::vector<NcxCkpt>& parked_cks, const std::vector<int>& req_ids,
                       const std::vector<uint64_t>& req_h, const std::vector<uint64_t>& req_b) {{
    size_t best = 0;
    for (const auto& c : parked_cks) {{
        const size_t pc = c.toks.size();
        if (pc >= req_ids.size()) continue;
        if (ncx_lcp(c.toks, req_ids, pc) < pc) continue;
        if (!ncx_imgs_prefix_match(c.imgs, req_h, req_b)) continue;
        if (pc > best) best = pc;
    }}
    return static_cast<int>(best);
}}

static std::vector<int> ckpt_lens(const std::vector<NcxCkpt>& cks, const std::vector<size_t>& sel) {{
    std::vector<int> out;
    for (size_t i : sel) out.push_back(static_cast<int>(cks[i].toks.size()));
    std::sort(out.begin(), out.end());
    return out;
}}

int main() {{
    const std::vector<NcxImgSig> imgs = {{{{111, 222, 16}}}};
    const std::vector<uint64_t> req_h = {{111}}, req_b = {{222}};

    // 1. Follow-up prefix reuse with trailing [THINK]=34, [/THINK]=35 at prompt end 86000.
    const int prompt_len = 86000, gen_end = 86400;
    std::vector<int> live = make_tokens(gen_end);
    live[prompt_len - 2] = 34;
    live[prompt_len - 1] = 35;

    std::vector<NcxCkpt> cks;
    for (int k = 1; k <= 9; ++k) cks.push_back(mk_ckpt(live, 4096 * (11 + k), imgs, true, true));
    cks.push_back(mk_ckpt(live, 85998, imgs, true, true));  // pre_tail
    cks.push_back(mk_ckpt(live, 86000, imgs, true, true));  // end_of_prompt
    cks.push_back(mk_ckpt(live, 86400, imgs, true, true));  // end_of_gen
    // Negative fixtures (must always be excluded).
    cks.push_back(mk_ckpt(live, 12, imgs, false, false));
    NcxCkpt past_len = mk_ckpt(live, 86400, imgs, false, false);
    past_len.toks.push_back(999);
    cks.push_back(std::move(past_len));
    cks.push_back(mk_ckpt(live, 4096, imgs, false, false, 1));
    cks.push_back(mk_ckpt(live, 4096, {{{{999, 222, 16}}}}, false, false));

    std::vector<int> req_stripped(live.begin(), live.begin() + 85998);
    req_stripped.push_back(777);
    std::vector<int> req_full(live.begin(), live.begin() + 86000);
    req_full.push_back(777);

    Engine e = make_engine();
    for (int cap : {{0, 2, 3}}) {{
        e.pos = gen_end;
        e.mtp.loaded = true;
        e.mtp.mpos = gen_end - 1;
        e.mtp.mpos_lo = gen_end - e.mtp.W_mtp;
        e.mtp.ring_max_written = gen_end;
        const size_t need = ncx_park_need_bytes(e, gen_end, live, imgs, cks, prompt_len, cap);
        NcxParkedConv p;
        ncx_park_save(e, p, live, imgs, cks, prompt_len, cap);
        assert(need == p.total_bytes());
        const int r_strip = best_reused(p.ckpts, req_stripped, req_h, req_b);
        const int r_full = best_reused(p.ckpts, req_full, req_h, req_b);
        if (cap == 0) {{
            assert(p.ckpts.size() == 12);
            assert(r_strip == 85998 && r_full == 86000);
            // Strict cap=0 parity with original unpatched need_bytes and save.
            const size_t need_o = ncx_park_need_bytes_orig(e, gen_end, live, imgs, cks);
            NcxParkedConv po;
            ncx_park_save_orig(e, po, live, imgs, cks);
            assert(need == need_o);
            assert(p.total_bytes() == po.total_bytes());
            assert(p.ckpts.size() == po.ckpts.size());
        }} else if (cap == 2) {{
            assert(p.ckpts.size() == 2);
            assert(r_strip == 85998 && r_full == 85998);
        }} else if (cap == 3) {{
            assert(p.ckpts.size() == 3);
            assert(r_strip == 85998 && r_full == 86000);
        }}
    }}

    // 2. Cap=0 default accounting parity when mtp_valid == false (deferred over-estimate stays unchanged).
    e.pos = gen_end;
    e.mtp.loaded = true;
    e.mtp.mpos = gen_end - 500;
    const size_t need_inv_o = ncx_park_need_bytes_orig(e, gen_end, live, imgs, cks);
    const size_t need_inv_p = ncx_park_need_bytes(e, gen_end, live, imgs, cks, prompt_len, 0);
    NcxParkedConv po_inv, pp_inv;
    ncx_park_save_orig(e, po_inv, live, imgs, cks);
    ncx_park_save(e, pp_inv, live, imgs, cks, prompt_len, 0);
    assert(need_inv_p == need_inv_o);
    assert(pp_inv.total_bytes() == po_inv.total_bytes());
    // Documented pre-existing over-estimate: 12 * H * 2 bytes (hprev cleared on save but counted in need).
    assert(need_inv_o == po_inv.total_bytes() + 12u * H * 2u);

    // 3. Exact need-vs-save parity when has_end == false and mtp_valid == true.
    std::vector<NcxCkpt> no_end(cks.begin(), cks.end());
    no_end.erase(no_end.begin() + 11);
    e.pos = gen_end;
    e.mtp.mpos = gen_end - 1;
    for (int cap : {{1, 2, 3}}) {{
        const size_t need = ncx_park_need_bytes(e, gen_end, live, imgs, no_end, prompt_len, cap);
        NcxParkedConv p;
        ncx_park_save(e, p, live, imgs, no_end, prompt_len, cap);
        assert(need == p.total_bytes());
        assert(p.ckpts.size() == static_cast<size_t>(cap));
        if (cap >= 2) assert(best_reused(p.ckpts, req_stripped, req_h, req_b) == 85998);
    }}

    // 4. Mixed tag boundaries (matching ncx_serve.inc:966-967 exact order: strip 35, then 34).
    bool has_end = false;
    // 4a. [35] only at prompt end 20000 -> strips 35 -> pre_tail 19999.
    std::vector<int> l35 = make_tokens(20200); l35[19999] = 35;
    std::vector<NcxCkpt> c35 = {{mk_ckpt(l35, 19999, {{}}), mk_ckpt(l35, 20000, {{}}), mk_ckpt(l35, 20200, {{}})}};
    assert((ckpt_lens(c35, ncx_select_park_ckpts(l35, {{}}, c35, 20200, 20000, 2, has_end)) == std::vector<int>{{19999, 20200}}));

    // 4b. [34] only at prompt end 20000 -> strips 34 -> pre_tail 19999.
    std::vector<int> l34 = make_tokens(20200); l34[19999] = 34;
    std::vector<NcxCkpt> c34 = {{mk_ckpt(l34, 19999, {{}}), mk_ckpt(l34, 20000, {{}}), mk_ckpt(l34, 20200, {{}})}};
    assert((ckpt_lens(c34, ncx_select_park_ckpts(l34, {{}}, c34, 20200, 20000, 2, has_end)) == std::vector<int>{{19999, 20200}}));

    // 4c. Reversed order [35, 34] at prompt end 20000 -> strips ONLY final 34 -> 19999 (does NOT strip 35).
    std::vector<int> l3534 = make_tokens(20200); l3534[19998] = 35; l3534[19999] = 34;
    std::vector<NcxCkpt> c3534 = {{mk_ckpt(l3534, 19998, {{}}), mk_ckpt(l3534, 19999, {{}}), mk_ckpt(l3534, 20000, {{}}), mk_ckpt(l3534, 20200, {{}})}};
    assert((ckpt_lens(c3534, ncx_select_park_ckpts(l3534, {{}}, c3534, 20200, 20000, 2, has_end)) == std::vector<int>{{19999, 20200}}));

    // 4d. Duplicate [34, 35, 35] -> strips final 35 only -> 19999 (does NOT strip second 35).
    std::vector<int> l343535 = make_tokens(20200); l343535[19997] = 34; l343535[19998] = 35; l343535[19999] = 35;
    std::vector<NcxCkpt> c343535 = {{mk_ckpt(l343535, 19997, {{}}), mk_ckpt(l343535, 19999, {{}}), mk_ckpt(l343535, 20000, {{}}), mk_ckpt(l343535, 20200, {{}})}};
    assert((ckpt_lens(c343535, ncx_select_park_ckpts(l343535, {{}}, c343535, 20200, 20000, 2, has_end)) == std::vector<int>{{19999, 20200}}));

    // 4e. Missing pre_tail falls back to end_of_prompt (86000).
    std::vector<NcxCkpt> no_pt(cks.begin(), cks.end());
    no_pt.erase(no_pt.begin() + 9);
    assert((ckpt_lens(no_pt, ncx_select_park_ckpts(live, imgs, no_pt, gen_end, prompt_len, 2, has_end)) == std::vector<int>{{86000, 86400}}));

    // 4f. Normal prompt (no trailing 34/35).
    std::vector<int> l_plain = make_tokens(86400);
    std::vector<NcxCkpt> c_plain = {{mk_ckpt(l_plain, 49152, {{}}), mk_ckpt(l_plain, 86000, {{}}), mk_ckpt(l_plain, 86400, {{}})}};
    assert((ckpt_lens(c_plain, ncx_select_park_ckpts(l_plain, {{}}, c_plain, 86400, 86000, 2, has_end)) == std::vector<int>{{86000, 86400}}));

    // 4g. Short prompt < 18 with trailing [34, 35] does not strip below 16.
    std::vector<int> l_short = make_tokens(17, true);
    std::vector<NcxCkpt> c_short = {{mk_ckpt(l_short, 16, {{}}), mk_ckpt(l_short, 17, {{}})}};
    assert((ckpt_lens(c_short, ncx_select_park_ckpts(l_short, {{}}, c_short, 17, 17, 1, has_end)) == std::vector<int>{{17}}));

    // 5. Repeated save/restore check on untouched ncx_park_restore() (pc=40960, high=80000, W=8192).
    const int saved_len = 80000;
    std::vector<int> p_live = make_tokens(saved_len);
    NcxParkedConv p;
    p.saved_len = saved_len;
    p.toks = p_live;
    p.dsa_kv.resize(8 * ncx_dsa_kv_layer_bytes(e, saved_len), 0);
    p.mtp_w = 8192;
    p.mtp_ring_max = saved_len;
    p.mtp_mpos = saved_len - 1;
    p.mtp_mpos_lo = saved_len - p.mtp_w;
    p.mtp_ring.resize(ncx_mtp_ring_bytes(e), 0);
    NcxCkpt ck_old = mk_ckpt(p_live, 40960, {{}}, true, true);
    Engine er = make_engine();
    size_t h2d = 0;
    g_h2d_calls = 0;
    g_h2d_bytes = 0;
    assert(ncx_park_restore(er, p, ck_old, h2d));
    assert(er.mtp.mpos == 40959 && er.mtp.mpos_lo == 40959 && er.mtp.ring_max_written == 80000);
    // Advance 128 cells per ncx_spec2.inc:446-448, save, restore -> ring stays 0 usable (high remains 80000).
    er.mtp.mpos += 128;
    er.mtp.mpos_lo = std::max(er.mtp.mpos_lo, er.mtp.mpos - er.mtp.W_mtp);
    er.mtp.ring_max_written = std::max(er.mtp.ring_max_written, er.mtp.mpos);
    er.pos += 128;
    NcxCkpt ck2;
    ck2.toks = make_tokens(er.pos);
    ncx_ckpt_save(er, ck2);
    ncx_ckpt_restore(er, ck2);
    assert(er.mtp.mpos == 41087 && er.mtp.mpos_lo == 41087 && er.mtp.ring_max_written == 80000);

    std::puts("ALL_CPP_CHECKS_OK");
    return 0;
}}
"""
            src_cpp = Path(tmp) / "test_harness.cpp"
            bin_cpp = Path(tmp) / "test_harness"
            src_cpp.write_text(harness, encoding="utf-8")
            subprocess.run(
                ["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror", str(src_cpp), "-o", str(bin_cpp)],
                check=True,
                capture_output=True,
                text=True,
            )
            run = subprocess.run([str(bin_cpp)], check=True, capture_output=True, text=True)
            self.assertIn("ALL_CPP_CHECKS_OK", run.stdout)

    def test_memory_savings_model_matches_ncx_constants(self) -> None:
        dq, dk, dv = 24 * 128, 24 * 3 * 128, 24 * 3 * 64
        ckpt_bytes = 32 * ((dq + dk + dv) * 3 * 2 + 24 * 64 * 128 * 4)
        self.assertEqual(ckpt_bytes, 28_409_856)
        dsa_bytes_per_tok = 8 * (2 * 272 + 128 * 2)
        self.assertEqual(dsa_bytes_per_tok, 6_400)
        mib = 1024 * 1024
        ring_bytes = 8192 * (256 * 2 + 8)
        self.assertEqual(ring_bytes, 4_259_840)

        dsa_86k = 86_000 * dsa_bytes_per_tok / mib
        entry_12 = dsa_86k + 12 * ckpt_bytes / mib
        entry_3 = dsa_86k + 3 * ckpt_bytes / mib
        entry_2 = dsa_86k + 2 * ckpt_bytes / mib
        saved_8_to_3_gib = 8 * (12 - 3) * ckpt_bytes / (1024 * mib)
        saved_8_to_2_gib = 8 * (12 - 2) * ckpt_bytes / (1024 * mib)

        self.assertAlmostEqual(dsa_86k, 524.902, places=2)
        self.assertAlmostEqual(entry_12, 850.026, places=2)
        self.assertAlmostEqual(entry_3, 606.184, places=2)
        self.assertAlmostEqual(entry_2, 579.090, places=2)
        self.assertAlmostEqual(saved_8_to_3_gib, 1.905, places=3)
        self.assertAlmostEqual(saved_8_to_2_gib, 2.117, places=3)
        self.assertEqual(int(6144 // entry_12), 7)
        self.assertTrue(8 * entry_12 > 6144)
        self.assertTrue(8 * entry_3 < 6144)
        self.assertTrue(8 * entry_2 < 6144)

    def test_sampled_mtp_gate_lockout_diagnostic(self) -> None:
        gate = 1.0
        ema = 1.0
        ema = 0.9 * ema + 0.1 * 0.85
        self.assertLess(ema, gate)
        self.assertAlmostEqual(ema, 0.985, places=6)
        ema_after_win = 0.9 * ema + 0.1 * 1.12
        self.assertLess(ema_after_win, gate)
        self.assertAlmostEqual(ema_after_win, 0.9985, places=6)


if __name__ == "__main__":
    unittest.main()
