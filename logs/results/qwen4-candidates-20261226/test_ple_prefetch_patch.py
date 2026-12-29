#!/usr/bin/env python3
"""Offline correctness and regression tests for ple-raw-prefetch-coalesced.patch.

Compiles the exact helper functions extracted from the patch's added C++ lines
with g++ (C++20, -Wall -Wextra -Werror) into a temporary directory and runs
positive, negative, boundary, overflow, gating, and synthetic 4K-chunk tests.
Requires no GPU, model weights, network access, or live engine checkout.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
PATCH_PATH = HERE / "ple-raw-prefetch-coalesced.patch"

CPP_HARNESS = r"""
#include <algorithm>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <limits>
#include <set>
#include <vector>

namespace test_ns {
__EXTRACTED__
}  // namespace test_ns

static void expect_runs(const std::vector<test_ns::PlePageRun>& got,
                        const std::vector<std::pair<uintptr_t, size_t>>& want,
                        const char* label) {
    if (got.size() != want.size()) {
        std::fprintf(stderr, "FAIL %s: got %zu runs, want %zu\n", label, got.size(), want.size());
        std::exit(1);
    }
    for (size_t i = 0; i < got.size(); ++i) {
        if (got[i].start != want[i].first || got[i].len != want[i].second) {
            std::fprintf(stderr, "FAIL %s[%zu]: got (%llu, %zu), want (%llu, %zu)\n",
                         label, i,
                         (unsigned long long) got[i].start, got[i].len,
                         (unsigned long long) want[i].first, want[i].second);
            std::exit(1);
        }
    }
}

static void test_gating() {
    using test_ns::ple_prefetch_reclaimable_env_on;
    using test_ns::should_prefetch_raw_rows;

    // Env parser: only exact "1" opts in.
    assert(!ple_prefetch_reclaimable_env_on(nullptr));
    assert(!ple_prefetch_reclaimable_env_on(""));
    assert(!ple_prefetch_reclaimable_env_on("0"));
    assert(!ple_prefetch_reclaimable_env_on("2"));
    assert(!ple_prefetch_reclaimable_env_on("10"));
    assert(!ple_prefetch_reclaimable_env_on("yes"));
    assert(!ple_prefetch_reclaimable_env_on(" 1"));
    assert(ple_prefetch_reclaimable_env_on("1"));

    // Truth table: locked==true or prefetch_enabled==false NEVER prefetches.
    assert(!should_prefetch_raw_rows(false, false, false, false));
    assert(!should_prefetch_raw_rows(false, false, true, true));
    assert(!should_prefetch_raw_rows(true, true, false, false));
    assert(!should_prefetch_raw_rows(true, true, true, true));
    // Default (#10560 parity): unlocked && !faulted only.
    assert(should_prefetch_raw_rows(true, false, false, false));
    assert(!should_prefetch_raw_rows(true, false, true, false));
    // Opt-in reclaimable mode: unlocked && faulted allowed.
    assert(should_prefetch_raw_rows(true, false, true, true));
    assert(should_prefetch_raw_rows(true, false, false, true));
}

static void test_coalescing() {
    using test_ns::coalesce_raw_row_pages;
    constexpr size_t kPage = 4096;
    // q4_lite compiled geometry: n_embd=2048, PLE_N_HEADS=16, PLE_HEAD_DIM=128.
    constexpr size_t kQ8 = 136;    // PLE_ROW_BYTES_Q8_0 = (128 / 32) * 34
    constexpr size_t kBf16 = 256;  // PLE_ROW_BYTES_BF16 = 128 * 2
    constexpr uintptr_t kBase = 0x100000000ull;

    // Negative / empty / invalid inputs.
    {
        const uint32_t r[] = {0};
        expect_runs(coalesce_raw_row_pages(kBase, 100, kQ8, nullptr, 1, kPage), {}, "null_rows");
        expect_runs(coalesce_raw_row_pages(kBase, 100, kQ8, r, 0, kPage), {}, "zero_n");
        expect_runs(coalesce_raw_row_pages(kBase, 100, 0, r, 1, kPage), {}, "zero_rb");
        expect_runs(coalesce_raw_row_pages(kBase, 100, kQ8, r, 1, 0), {}, "zero_page");
        expect_runs(coalesce_raw_row_pages(kBase, 100, kQ8, r, 1, 4095), {}, "non_pow2_page");
    }

    // Single aligned Q8_0 row (0..136).
    {
        const uint32_t r[] = {0};
        expect_runs(coalesce_raw_row_pages(kBase, 100, kQ8, r, 1, kPage),
                    {{kBase, kPage}}, "single_aligned");
    }

    // Row 30 straddles 4 KiB: 30 * 136 = 4080 .. 4216 -> [0, 8192).
    {
        const uint32_t r[] = {30};
        expect_runs(coalesce_raw_row_pages(kBase, 100, kQ8, r, 1, kPage),
                    {{kBase, 2 * kPage}}, "q8_straddle");
    }

    // 30 distinct Q8_0 rows fit in page 0 (0..4079) -> 1 run (30x fewer syscalls).
    {
        uint32_t r[30];
        for (uint32_t i = 0; i < 30; ++i) r[i] = i;
        expect_runs(coalesce_raw_row_pages(kBase, 100, kQ8, r, 30, kPage),
                    {{kBase, kPage}}, "q8_same_page_30");
    }

    // Duplicate rows deduplicate to 1 run.
    {
        const uint32_t r[] = {5, 5, 5, 5};
        expect_runs(coalesce_raw_row_pages(kBase, 100, kQ8, r, 4, kPage),
                    {{kBase, kPage}}, "duplicates");
    }

    // Unsorted adjacent pages coalesce; distant page stays disjoint.
    {
        const uint32_t r[] = {31, 1000, 0};  // pages: 1, distant, 0
        const uintptr_t p_far = kBase + (((size_t) 1000 * kQ8) & ~(kPage - 1));
        expect_runs(coalesce_raw_row_pages(kBase, 2000, kQ8, r, 3, kPage),
                    {{kBase, 2 * kPage}, {p_far, kPage}}, "unsorted_coalesce_and_gap");
    }

    // Aligned BF16 (256 B) fits 16 exact rows per page; with base+32, row 15 = 3872..4128 straddles [0, 8192).
    {
        const uint32_t r15[] = {15};
        expect_runs(coalesce_raw_row_pages(kBase, 100, kBf16, r15, 1, kPage),
                    {{kBase, kPage}}, "bf16_aligned_row15");
        expect_runs(coalesce_raw_row_pages(kBase + 32, 100, kBf16, r15, 1, kPage),
                    {{kBase, 2 * kPage}}, "bf16_base32_straddle_row15");
    }

    // Out-of-range rows (including UINT32_MAX) are skipped safely.
    {
        const uint32_t r[] = {10, 11, std::numeric_limits<uint32_t>::max(), 0};
        expect_runs(coalesce_raw_row_pages(kBase, 10, kQ8, r, 4, kPage),
                    {{kBase, kPage}}, "oob_skipped");
        const uint32_t all_oob[] = {10, 100, std::numeric_limits<uint32_t>::max()};
        expect_runs(coalesce_raw_row_pages(kBase, 10, kQ8, all_oob, 3, kPage),
                    {}, "all_oob");
    }

    // Address / rounding overflow near UINTPTR_MAX is skipped without UB.
    {
        const uint32_t r[] = {0, 1};
        const uintptr_t near_max = std::numeric_limits<uintptr_t>::max() - 100;
        expect_runs(coalesce_raw_row_pages(near_max, 10, kQ8, r, 2, kPage),
                    {}, "addr_overflow");
        const uintptr_t round_max = std::numeric_limits<uintptr_t>::max() - 2048;
        expect_runs(coalesce_raw_row_pages(round_max, 10, kQ8, r, 1, kPage),
                    {}, "round_overflow");
    }
}

static void verify_exact_page_parity(uintptr_t base, uint64_t n_rows, size_t rb,
                                     const std::vector<uint32_t>& rows,
                                     size_t page_size, const char* label,
                                     size_t max_expected_runs) {
    const auto runs = test_ns::coalesce_raw_row_pages(base, n_rows, rb, rows.data(), rows.size(), page_size);
    std::set<uintptr_t> ref_pages;
    for (uint32_t row : rows) {
        if ((uint64_t) row >= n_rows) continue;
        const uintptr_t r0 = base + (uintptr_t) row * rb;
        const uintptr_t r1 = r0 + rb;
        const uintptr_t p0 = r0 & ~(uintptr_t) (page_size - 1);
        const uintptr_t p1 = (r1 + page_size - 1) & ~(uintptr_t) (page_size - 1);
        for (uintptr_t p = p0; p < p1; p += page_size) ref_pages.insert(p);
    }
    std::set<uintptr_t> got_pages;
    for (size_t i = 0; i < runs.size(); ++i) {
        assert(runs[i].len > 0 && (runs[i].len % page_size) == 0);
        assert((runs[i].start % page_size) == 0);
        if (i > 0) assert(runs[i - 1].start + runs[i - 1].len < runs[i].start);  // strictly disjoint & non-adjacent
        for (size_t off = 0; off < runs[i].len; off += page_size) got_pages.insert(runs[i].start + off);
    }
    if (got_pages != ref_pages) {
        std::fprintf(stderr, "FAIL %s: page set mismatch (got %zu, ref %zu)\n",
                     label, got_pages.size(), ref_pages.size());
        std::exit(1);
    }
    if (runs.size() > max_expected_runs) {
        std::fprintf(stderr, "FAIL %s: got %zu runs, expected <= %zu\n",
                     label, runs.size(), max_expected_runs);
        std::exit(1);
    }
}

static void test_4k_chunk_patterns() {
    constexpr size_t kPage = 4096;
    constexpr size_t kQ8 = 136;  // q4_lite PLE_ROW_BYTES_Q8_0
    constexpr uintptr_t kBase = 0x200000000ull;
    constexpr uint64_t kRows = 160003584ull;  // 160,003,584 * 136 B = 20.266 GiB
    constexpr size_t kChunkRows = 4096 * 16;  // C=4096 * PLE_N_HEADS=16 = 65,536 (8.5 MiB raw)

    // Boilerplate/repeated tokens: 64 unique rows repeated across 65,536 slots -> <= 64 runs.
    std::vector<uint32_t> repeated(kChunkRows);
    for (size_t i = 0; i < kChunkRows; ++i) repeated[i] = (uint32_t) ((i % 64) * 100003u);
    verify_exact_page_parity(kBase, kRows, kQ8, repeated, kPage, "chunk_repeated", 64);

    // Sequential rows: 65,536 contiguous rows -> exactly 1 run instead of 65,536 syscalls.
    std::vector<uint32_t> seq(kChunkRows);
    for (size_t i = 0; i < kChunkRows; ++i) seq[i] = (uint32_t) i;
    verify_exact_page_parity(kBase, kRows, kQ8, seq, kPage, "chunk_sequential", 1);

    // Deterministic scattered rows across 20.3 GiB: exact parity, never exceeds row count.
    std::vector<uint32_t> scattered(kChunkRows);
    uint64_t x = 0x9e3779b97f4a7c15ull;
    for (size_t i = 0; i < kChunkRows; ++i) {
        x ^= x >> 12; x ^= x << 25; x ^= x >> 27;
        scattered[i] = (uint32_t) ((x * 0x2545f4914f6cdd1dull) % kRows);
    }
    verify_exact_page_parity(kBase, kRows, kQ8, scattered, kPage, "chunk_scattered", kChunkRows);
}

int main() {
    test_gating();
    test_coalescing();
    test_4k_chunk_patterns();
    std::printf("OK: all PLE coalesced prefetch tests passed\n");
    return 0;
}
"""


def extract_added_helpers(patch_text: str) -> str:
    added = []
    in_hunk = False
    for line in patch_text.splitlines():
        if line.startswith("@@"):
            in_hunk = True
            continue
        if in_hunk and line.startswith("+") and not line.startswith("+++"):
            added.append(line[1:])
    src = "\n".join(added)
    marker = "// Issue OS page read-ahead"
    idx = src.find(marker)
    if idx <= 0:
        raise ValueError("could not locate helper boundary in patch")
    snippet = src[:idx].strip()
    if not snippet.startswith("struct PlePageRun"):
        raise ValueError("unexpected start of extracted patch helpers")
    return snippet


class PlePrefetchPatchTests(unittest.TestCase):
    def test_patch_hygiene_and_scope(self) -> None:
        self.assertTrue(PATCH_PATH.is_file(), f"missing {PATCH_PATH}")
        text = PATCH_PATH.read_text(encoding="utf-8")
        headers = [l for l in text.splitlines() if l.startswith("--- ") or l.startswith("+++ ")]
        self.assertEqual(
            headers,
            ["--- a/engine/src/kernels/ngram.cpp", "+++ b/engine/src/kernels/ngram.cpp"],
        )
        # Ensure forbidden switches or personal paths never enter the patch.
        for forbidden in ("STRATA_NV8211", "STRATA_PCIE_FAST_LINK", "/home/", ".local/", ".ts.net"):
            self.assertNotIn(forbidden, text)
        # Verify both raw gather entry points are wired through should_prefetch_raw_rows.
        self.assertEqual(text.count("+    if (should_prefetch_raw_rows("), 2)
        self.assertEqual(text.count("+    if (n_tokens > std::numeric_limits<size_t>::max() / (size_t) PLE_N_HEADS) return false;"), 2)
        # Ensure the opt-in env variable is literal and exact-matched.
        self.assertIn('std::getenv("STRATA_PLE_PREFETCH_RECLAIMABLE")', text)

    def test_extracted_cpp_helpers_compile_and_pass(self) -> None:
        gxx = shutil.which("g++")
        if gxx is None:
            self.skipTest("g++ not available")
        patch_text = PATCH_PATH.read_text(encoding="utf-8")
        helpers = extract_added_helpers(patch_text)
        code = CPP_HARNESS.replace("__EXTRACTED__", helpers)
        with tempfile.TemporaryDirectory(prefix="ple_prefetch_test_") as td:
            src_path = Path(td) / "harness.cpp"
            bin_path = Path(td) / "harness"
            src_path.write_text(code, encoding="utf-8")
            comp = subprocess.run(
                [gxx, "-std=c++20", "-O2", "-Wall", "-Wextra", "-Werror", str(src_path), "-o", str(bin_path)],
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(comp.returncode, 0, f"compile failed:\n{comp.stderr}")
            run = subprocess.run([str(bin_path)], capture_output=True, text=True, timeout=30)
            self.assertEqual(run.returncode, 0, f"test binary failed:\n{run.stdout}\n{run.stderr}")
            self.assertIn("OK:", run.stdout)

    def test_extractor_rejects_corrupted_patch(self) -> None:
        with self.assertRaises(ValueError):
            extract_added_helpers("--- a/x\n+++ b/x\n@@ -1 +1 @@\n+int x = 0;\n")

    def test_no_unwanted_files_or_secrets_in_dir(self) -> None:
        allowed = {"README.md", "ple-raw-prefetch-coalesced.patch", "test_ple_prefetch_patch.py"}
        actual = {p.name for p in HERE.iterdir() if p.is_file() and not p.name.endswith(".pyc")}
        self.assertEqual(actual, allowed)
        for name in allowed:
            body = (HERE / name).read_text(encoding="utf-8")
            if name == "test_ple_prefetch_patch.py":
                continue
            self.assertIsNone(re.search(r"/home/[A-Za-z0-9_.-]+", body), f"personal path in {name}")
            self.assertNotIn(".ts.net", body, f"hostname in {name}")
            self.assertIsNone(re.search(r"\b100\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", body), f"tailscale IP in {name}")


if __name__ == "__main__":
    unittest.main()
