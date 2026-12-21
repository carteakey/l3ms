> Sanitized archive of `.local/nemochonk-recovery/nemoscratch/recovery.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Recovery Report: wave 9 nemoscratch (task-006)

**Seat:** nemoscratch
**Recovery date:** 2026-12-19
**Cause:** Reboot deleted `/tmp/<WORK_DIR>` (original scratch worktree, patch, report, build dir)
**Recovery method:** Recreated from chat context (all 4 source edits preserved verbatim in conversation history) + archived spec/result files

---

## 1. Intended baseline

| Item | Value |
|---|---|
| Base tree | `<L3MS_ROOT>/vendor/strata-nemochonk-ab/src-pre` (READ-ONLY, never edited) |
| Baseline file | `engine/src/nemochonk/nc_engine.cu` |
| Baseline MD5 | `4de3b91227ab9dcb0c6dc715ccc67f51` |
| Baseline SHA-256 | `db07627b331fcabc637a3f7514cab47e968250f1c2817aca8d6f658eef88f723` |
| Baseline size | 322,305 bytes |
| Baseline verified post-recovery | Yes -- md5 unchanged, `src-pre` untouched |

Note: the `src-pre` git worktree had pre-existing uncommitted changes (1155 insertions/125 deletions vs HEAD) before the original session began. The patch is generated against the **working tree state**, not git HEAD.

---

## 2. Recovered artifacts

All artifacts recreated in `<L3MS_ROOT>/.local/nemochonk-recovery/nemoscratch/`:

| Artifact | SHA-256 | Size | Status |
|---|---|---|---|
| `strata-scratch-skew.patch` | `d23f3be456d51042b68a4f6a7d1b6f49efe09d74accc7f3f81407966d889457c` | 9,672 B | **Byte-exact recovery** (172 lines, matches original) |
| `strata-scratch-skew.md` | `35cea15066087c9bfab2c64fd9d0eba4d69356b356a816b67be51088af8b4243` | 17,151 B | Recovered from archived `task-006.result.md` |
| `worktree/engine/src/nemochonk/nc_engine.cu` | `d5983ea7f370d65756ffb5a07e2195120fd3a4dffebc7d2e568cb67b08e53548` | 330,574 B | **Byte-exact recovery** (MD5 `ab78bb5c85f296c4d1bd5dec918dd7a9` matches original session) |
| `original-spec.md` | (reference copy) | 2,855 B | Recovered from archived `task-006.spec.md` |

### Byte-exactness evidence

- Modified `nc_engine.cu`: **330,574 bytes**, MD5 `ab78bb5c85f296c4d1bd5dec918dd7a9` -- identical to the file produced in the original (pre-reboot) session.
- Patch: **172 lines**, **9,672 bytes** -- identical line count and byte size to the original patch.
- All 4 edits reapplied verbatim from chat context:
  1. Helper functions (`nc_compact_prefill_scratch_on()`, `nc_compact_chunk_cap()`, `nc_skew_slots_on()`, `nc_skew_min_slots()`) after `nc_effective_reserve_gib()`
  2. Tmax cap block after auto-detection in `NcEngine::load()`
  3. Skew-aware slot allocator between `moe_slots` init and MTP cap block (incorporating the `std::greater` -> lambda change)

---

## 3. git apply --check verification

**Command:**
```bash
cd <L3MS_ROOT>/vendor/strata-nemochonk-ab/src-pre
git apply --check <L3MS_ROOT>/.local/nemochonk-recovery/nemoscratch/strata-scratch-skew.patch
```

**Result:** Exit 0, no output -- **CLEAN**. Patch applies cleanly against the `src-pre` working tree.

---

## 4. Original compile check (pre-reboot, for reference)

The original session achieved a full compile pass before the reboot:

- **Standalone nvcc** (CPU-only): exit 0, object file 3,899,256 bytes, zero errors
- **Full cmake/ninja sm_89 build**: exit 0, all 13 targets (`libnemochonk_core.a` 8,396,318 B, `strata-nemochonk` 7,525,304 B, `nc_unit_test`)
- Build directory was at `/tmp/<WORK_DIR>/wave9/scratch/build` -- **destroyed by reboot**, not recovered

No recompile was attempted during recovery (CPU-only constraint, `llama-swap` may be active). The patch content is byte-identical to what was compile-verified pre-reboot.

---

## 5. What was NOT recovered

| Item | Status |
|---|---|
| `/tmp/<WORK_DIR>/wave9/scratch/build/` (cmake/ninja build dir) | **Lost** -- was in `/tmp`, destroyed by reboot. Build artifacts (`.o`, `.a`, binary) not recovered. |
| `/tmp/<WORK_DIR>/wave9/scratch/compile.log` | **Lost** -- was in `/tmp`. Compile receipt preserved in archived result.md. |
| `/tmp/nc_engine_syntax_check.o` | **Lost** -- was in `/tmp`. |
| Original patch file at `/tmp/<WORK_DIR>/wave9/strata-scratch-skew.patch` | **Recovered byte-exact** -- recreated at recovery path (see section 2). |

---

## 6. Patch content summary (what the patch does)

Only `engine/src/nemochonk/nc_engine.cu` changed (172-line diff, 4 hunks):

1. **`NC_COMPACT_PREFILL_SCRATCH=1`** (default off): caps `Tmax` at `NC_COMPACT_CHUNK` (default 512) after auto-detection. All 55 Tmax-scaling scratch buffers (440.4 KiB/token) + prefill loop sub-chunk automatically. At chunk=4096: scratch drops ~2.05 GiB -> ~0.32 GiB (**-84%**), recovering ~24 expert slots/layer.

2. **`NC_SKEW_SLOTS=1`** (default off): greedy marginal-gain per-layer expert slot allocator using loaded `.eprof` hit counts. Starts at `NC_SKEW_MIN_SLOTS` (default 16), assigns remaining slots to maximize covered hits within the same byte budget. Mutually exclusive with `NC_MTP_VRAM_SLOTS`. Prints min/mean/max slots + hit% delta in `[nc]` load receipt.

Full details in `strata-scratch-skew.md` (companion report).
