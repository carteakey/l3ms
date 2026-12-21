> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/review/prefill-probe-fix-static.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 10 re-review: probe blocker fixes (B1 + B2)

Reviewer seat: `nemoprefill-design` (independent read-only targeted re-review) · Performed 2026-12-20 (UTC)
Deliverable: `review/prefill-probe-fix-static.md`
Constraints honored: read-only. No source edits, no builds, no binary execution, no GPU, no service changes, no commits, no dispatch. Only this report was written.
Original review: `review/prefill-probe-static.md` (which found blocking defects B1 and B2).

## Citation convention

- `P:L` = post-fix probe source `nc_prefill_probe.cu` (line numbers from the post-fix file, 969 lines)
- `E:L` = fix2 `nc_engine.cu`

---

## 1. Integrity verification (re-performed, read-only)

| Check | Expected | Actual | Result |
|---|---|---|---|
| Binary SHA-256 | `9e81aa03…b4fb87` | `9e81aa03…b4fb87` | ✔ |
| Increment patch SHA-256 | `651dbaa0…138b0` | `651dbaa0…138b0` | ✔ |
| `nc_prefill_probe.cu` SHA-256 | `1bafa11b…35667` (per fix-result.md) | `1bafa11b…35667` | ✔ |
| `nc_probe_sha256.hpp` SHA-256 | unchanged `58f23f4b…143ade` | `58f23f4b…143ade` | ✔ |
| `CMakeLists.txt` SHA-256 | unchanged `670dee49…b33c29` | `670dee49…b33c29` | ✔ |
| `nc_kernels.cu` probe vs fix2 | byte-identical | `08b4ed63…0f60fc` both | ✔ |
| `git apply --check` (forward, vs fix2 base) | rc=0 | rc=0 | ✔ |
| `git apply --check -R` (reverse, vs probe worktree) | rc=0 | rc=0 | ✔ |
| JSON format self-test (6 cases) | PASS | PASS (`json-format-selftest.log`) | ✔ |
| SHA-256 self-test | PASS | PASS (`sha256-selftest.log`) | ✔ |

---

## 2. B1 verification — fail-open early stop

**Verdict: FIXED. All four sub-defects addressed correctly.**

### B1.1 — Distinct exit code 9 on early stop

P:960-965 (in `main`, after teardown):
```cpp
if (g_stopped_early) {
    std::printf("nc_prefill_probe: STOPPED EARLY (partial run) - exit 9, pass=false; reason: %s\n", ...);
    write_json_and_exit(9);
}
std::printf("nc_prefill_probe: PASS (all sizes byte-exact parity, no CUDA/RAM errors)\n");
write_json_and_exit(0);
```
Early stop now exits **9**, not 0. The normal pass path exits 0. ✔

### B1.2 — Top-level `pass` is defense-in-depth false on early stop

P:145 (in `write_json_and_exit`):
```cpp
j += "  \"pass\": " + std::string((exit_code == 0 && !g_stopped_early) ? "true" : "false") + "\n}\n";
```
Even if some future code path called `write_json_and_exit(0)` with `g_stopped_early=true`, the JSON would still emit `"pass": false`. Defense-in-depth confirmed. ✔

The JSON self-test `case3_stopped_exit0_defense` explicitly validates this: "DEFENSE: stopped+exit0 => pass=false (not pass=true)". ✔

### B1.3 — Zero-pair sizes emit `summary: null`, not zero-valued statistics

P:688-693 (in `run_size`, JSON assembly):
```cpp
if (pairs_completed == 0) {
    o += "    \"summary\": null,\n";
    o += "    \"summary_note\": \"stopped before any pair completed; no measurement\",\n";
} else {
    o += "    \"summary\": {"; ... // full statistics
}
```
When zero pairs complete, no `median_*`, `spread_*`, `*_gbps`, or `speedup_*` keys are emitted at all. The human-readable stdout also prints "no pairs completed (stopped early); no measurement emitted" (P:653-654) instead of zero-valued medians. ✔

The JSON self-test `case4_zero_pairs` confirms: "summary is null", "summary_note present", "no median keys anywhere in size object". ✔

### B1.4 — `measurement_complete` accurately compares completed vs requested

P:647: `const bool measurement_complete = (pairs_completed == g_cfg.pairs);`
P:711: emitted as `"measurement_complete": true/false` per size.

Correct: true only when all requested pairs completed. Partial sizes get `false`. Zero-pair sizes get `false`. ✔

### Exit path audit (all paths checked)

| Path | Exit code | Top-level `pass` | Correct? |
|---|---|---|---|
| Full pass (all sizes, all pairs) | 0 | true | ✔ |
| Early stop between sizes | 9 | false | ✔ |
| Early stop mid-size, 0 pairs | 9 | false, `summary: null` | ✔ |
| Early stop mid-size, partial pairs | 9 | false, `measurement_complete: false` | ✔ |
| Error via `fail()` (any stage) | 2-8 | false | ✔ |
| Hypothetical stop+exit 0 (defense) | 0 | **false** (due to `!g_stopped_early`) | ✔ |
| All sizes skipped (`> max_arena_bytes`) | 0 | true | ⚠ see N1 below |

---

## 3. B2 verification — MemAvailable pre-check reserves both allocations

**Verdict: FIXED. Overflow-safe subtract-based arithmetic, correct allocation order.**

### B2.1 — Pre-check reserves arena + pageable source

P:460-488 (in `run_size`):
```cpp
const size_t used = (size_t)ctx.n_experts * kPair;
const unsigned long long used_ull = (unsigned long long)ctx.n_experts * (unsigned long long)kPair;

ctx.mem_before = mem_available_bytes();
const unsigned long long floor_b = (unsigned long long)(g_cfg.mem_floor_gib * 1073741824.0);
bool floor_ok = true;
if (ctx.mem_before != ~0ull) {
    if (ctx.mem_before < floor_b) {
        floor_ok = false;
    } else {
        const unsigned long long above_floor = ctx.mem_before - floor_b;
        if (arena_bytes > above_floor) floor_ok = false;
        else if (used_ull > above_floor - arena_bytes) floor_ok = false;
    }
}
```

This is logically equivalent to `mem_before >= floor_b + arena_bytes + used_ull`, computed with subtraction to avoid overflow. Verification of the arithmetic:

1. `mem_before >= floor_b` — first guard
2. `above_floor = mem_before - floor_b` — safe (no underflow, guarded by step 1)
3. `arena_bytes <= above_floor` — equivalent to `mem_before >= floor_b + arena_bytes`
4. `used_ull <= above_floor - arena_bytes` — safe (no underflow, guarded by step 3), equivalent to `mem_before >= floor_b + arena_bytes + used_ull`

**Overflow safety confirmed**: no addition that could wrap. The additive form `floor_b + arena_bytes + used_ull` could overflow `unsigned long long` for extreme values; the subtract-based form cannot. ✔

### B2.2 — Allocation order verified

The fix receipt states the staging ring is allocated in `main` before the sweep. Verified in source:

- `main` calls `alloc_dst_ring(g_dst_direct, …)`, `alloc_dst_ring(g_dst_bounce, …)`, `alloc_stage_ring(g_stage, …)` at P:908-910 — all **before** the sweep loop at P:928.
- `alloc_stage_ring` allocates `g_stage.h` via `cudaMallocHost` (pinned host, `ring * kPair` = ~25.5 MiB at ring=8) at P:296-298.
- Therefore every `mem_available_bytes()` reading inside `run_size` already reflects the fixed staging ring and device buffers. The pre-check correctly reserves only the **new per-size** allocations (arena + source). ✔

### B2.3 — Post-allocation check unchanged

P:529-533: `if (ctx.mem_after != ~0ull && ctx.mem_after < floor_b)` — still present as a second line of defense. ✔

---

## 4. Converter, timing, parity, and sweep unchanged

**Verdict: CONFIRMED unchanged.** Verified by direct source inspection:

| Component | Status |
|---|---|
| `convert_one_expert` (converter call args) | Identical to pre-fix — same `nc_convert_mxfp4_raw_to_ocp_gpu` invocation with same argument layout |
| `direct_expert` (bounds checks, guard, converter call, event record) | Identical |
| `bounce_expert` (stage guard, memcpys, H2D, dst guard, converter, event records) | Identical |
| `run_direct_pass` / `run_bounce_pass` (event placement, chrono, elapsed) | Identical |
| `parity_one_expert` (sentinel init, compare kernel, sync, D2H) | Identical |
| Paired measurement loop (alternating `direct_first = (p % 2 == 0)`, interleaved) | Identical |
| Warmup loop (2 pairs discarded) | Identical |
| Size sweep defaults (`4194304,6684672,67108864,268435456,1073741824`) | Identical |
| `nc_kernels.cu` / `nc_kernels.cuh` | Byte-identical to fix2 (SHA `08b4ed63…` / `ce850940…`) |
| `nc_probe_sha256.hpp` | Byte-identical to pre-fix (SHA `58f23f4b…`) |
| `CMakeLists.txt` | Byte-identical to pre-fix (SHA `670dee49…`) |

The only source file that changed is `nc_prefill_probe.cu` (old SHA `da85e485…` → new SHA `1bafa11b…`), and the changes are confined to: the `write_json_and_exit` pass logic, the `run_size` MemAvailable pre-check, the `run_size` JSON summary/zero-pair handling, the `measurement_complete` field, the `main` exit-9 path, the CLI help text, and the file-header comment. No measurement logic was touched.

---

## 5. GO/NO-GO for one supervisor-run GPU probe

### Verdict: **GO**

Both blocking defects from the original review are correctly fixed. No new blocking defects found.

### Non-blocking observation

**N1 — All-sizes-skipped edge case**: If every requested size exceeds `--max-arena-bytes`, the sweep loop skips all sizes, `g_stopped_early` stays false, and the probe exits 0 with `pass: true` and `sizes: [{skipped: true, …}, …]`. No measurement was performed. This requires the supervisor to explicitly pass `--max-arena-bytes` below all default sizes (the default is 1 GiB and all default sizes are ≤ 1 GiB, so the planned command does not trigger this). The skip records are clearly labeled `"skipped": true`, making this detectable. Not blocking because the planned supervisor command uses defaults and the supervisor receipt requirements below explicitly reject skipped sizes.

### Supervisor receipt requirements (repeat from dispatch)

When reading the probe receipt, the supervisor **must** verify all of:

1. **Exit code is 0** (not 9, not 2-8).
2. **Top-level `"pass": true`** AND **`"stopped_early": false`**.
3. **No skipped sizes**: every entry in `sizes[]` must NOT have `"skipped": true`.
4. **Every size has `"measurement_complete": true`** (i.e., `pairs_completed == pairs_requested`).
5. **Every size has a non-null `"summary"`** with populated median/spread/throughput fields.
6. **Every size has `"parity": {"mismatches": 0, "pass": true}`**.
7. **`"errors": []`** is empty.
8. **Binary and source hashes** in the receipt match the expected post-fix values (`binary_sha256` = `9e81aa03…`, `nc_prefill_probe.cu` = `1bafa11b…`, `nc_kernels.cu` = `08b4ed63…`).

Any deviation from the above means the receipt is invalid and the probe must be re-run.

### What the probe will and will not prove (unchanged from original review)

**Will prove**: whether direct kernel reads from a pinned arena are bandwidth-competitive with the bounce path for the exact fix2 converter at real model geometry; byte-exact parity for every expert at every size; bandwidth scaling across 4 MiB → 1 GiB; component cost breakdown.

**Will not prove**: end-to-end prefill speedup (no model loaded); real GGUF byte behavior (synthetic source); engine cold-stage loop fidelity (per-expert vs per-batch guards); whether larger arenas help; multi-GPU; quality impact (top-1/KLD).
