> Sanitized archive of `.local/nemochonk-recovery/nemoscratch/fix-review-1-result.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Fix Round 1 Result: nemoscratch (task-006)

**Date:** 2026-12-19
**Review:** `.local/nemochonk-recovery/review/patch-review-1.md` (verdict: block)
**Baseline:** `src-pre` working tree, dirty-diff SHA-256 `5ffaa30a5116e465eda7cc3fd60d0715756a96c06800bd811a251e772de64284`, HEAD `545158e5bb1efe057a134a6117883744731b8b47`
**Constraints honored:** CPU-only, no GPU, no build, no commit/push, no `/tmp` deliverables, `src-pre` untouched, llama-swap left active

---

## 1. Changes by review item

### S1 — Budget feasibility (BLOCKER, fixed)

**Problem:** `min_slots` initial usage could exceed `budget_b`; the greedy loop was skipped but the over-budget result was still installed.

**Fix in `strata-skew-slots.patch`:**
- Clamp `min_slots` to `max_feasible_min = (budget_b - mtp_share_b) / (skewable * max_eb_skewable)` before initialization; print a clamp warning.
- After initialization, if `used_b > budget_b`, clear `slots` and fall back to uniform with a warning.
- After the greedy loop, assert `used_b <= budget_b`; on violation, clear `slots` and fall back to uniform with an INTERNAL ERROR warning.
- Zero-byte layers (`eb.total() == 0`) are skipped in the greedy loop (`cost == 0` check) and cannot absorb infinite slots.

**Fixtures:** S1a (infeasible minimum clamps), S1b (minimum>uniform), S1c (zero-byte layer), S1d (MTP-head budget share), S1e (final usage within budget). All pass.

### S2 — Compute geometry, not allocation-only (BLOCKER, fixed by documentation + guardrails)

**Problem:** capping `opts_.max_chunk` changes kernel selection (WY threshold 32), `chunk<=6` quant/graph paths, MTP depth clamping, and remainder-chunk behavior — not just buffer sizes. The original comments framed it as allocation-only.

**Fix in `strata-compact-scratch.patch`:**
- Rewrote the helper comment to explicitly document all compute-geometry effects (prompt step, forward loop chunk, GDP/DSA/dense/MoE shapes, WY vs register recurrence, `chunk<=6` paths, MTP depth/cache boundaries).
- Added `kCompactMinCap = 32`: caps below 32 are rejected to the default 512 (below 32 flips GDP to the register recurrence).
- Added a runtime warning when `Tmax % cap != 0` (remainder chunk enters different kernel/graph paths).
- Updated the load-time receipt to say "compute geometry changes too (experimental, needs top-1/KLD + MTP A/B before promotion)" instead of "freed VRAM flows to expert slots."
- Did **not** separate scratch allocation from compute `max_chunk` — that requires deep restructuring of the forward pass. The switch is documented as experimental with explicit geometry warnings; teacher-forced top-1/KLD + MTP A/B is required before any promotion claim.

**Fixtures:** S2a (cap<32 rejected), S2b (cap=2 rejected), S2c (non-multiple warns), S2d (valid multiple no warning), S2e (cap>=tmax no-op), S2f (off no-op), S2g (unset defaults to 512). All pass.

### Fix 3 — Zero-gain stop + deterministic tie-breaking (fixed)

**Problem:** no `best_gain == 0` stop; strict `>` made the first layer win all ties, concentrating slots on flat profiles without hit-rate reason.

**Fix in `strata-skew-slots.patch`:**
- Added `if (best_i < 0 || best_gain == 0) break;` — stops when no hit-rate gain is available.
- Tie-breaking: among equal gain/cost ratios, prefer the layer with **fewest current slots** (flat profiles distribute evenly), then lowest layer index (deterministic).

**Fixtures:** Fix 3a (flat profile distributes evenly), Fix 3b (zero profile falls back), Fix 3c (zero-gain stop), Fix 3d (tied layers deterministic), Fix 3e (tie-break distributes evenly). All pass.

### Fix 4 — NC_MTP_VRAM_SLOTS interaction (fixed)

**Problem:** skew silently overrode an explicit `NC_MTP_VRAM_SLOTS` cap.

**Fix in `strata-skew-slots.patch`:** combination is now **rejected** — if both are set, skew is undone (slots reset to uniform), the MTP cap is skipped, and a clear "mutually exclusive; unset one" warning is printed. The user must choose one switch.

**Fixtures:** Fix 4a (combination rejected, falls back to uniform), Fix 4b (skew alone works). All pass. MTP on/off and elastic on/off paths are statically unchanged when skew is off (default-off inertness preserved).

### Fix 5 — Scope gating + nonuniform reporting (fixed)

**Problem:** covered-hit claims assumed all experts are eligible (non-GGUF loaders sort only a subset; peer coverage absent); load summary printed the first trunk layer's count as if uniform.

**Fix in `strata-skew-slots.patch`:**
- Added a scope gate: skew only applies when `n_gpus == 1`, no peer is active, and **all** MoE layers have `gguf_src != nullptr` (the GGUF loader's stable hot-sort matches the prefix-sum top-s model). On non-GGUF/peer/multi-GPU, falls back to uniform with a warning.
- Receipt now says "covered hits (GGUF eligible set)" and "nonuniform slots/layer."
- `report_slots` now reports the **minimum** across trunk layers when skew is active, with a "nonuniform expert slots" warning, instead of printing the first trunk layer as if uniform.

**Fixtures:** Fix 5a (non-GGUF falls back), Fix 5b (no eprof falls back). All pass.

### Fix 6 — Arithmetic + terminology (fixed)

**Problem:** comments said "proportionally" (it is greedy marginal hits-per-byte); slot-gain claims (+17-23, +24) were not derived from a consistent budget; exact slot size is 3,342,336 bytes.

**Fix:**
- Helper comment now says "greedy marginal hits-per-byte" and "NOT proportional allocation."
- Compact comment now states the exact per-slot cost (3,342,336 bytes for MXFP4 I=4096 L=768) and says the ~1.5 GiB linear-buffer reduction is "worth ~16.8 slots/layer across 28 MoE layers; the actual slot gain must be measured via cudaMemGetInfo before/after, not estimated."
- Removed all unsupported slot-gain numbers from code comments.

**Fixtures:** arithmetic verification confirms slot size = 3,342,336 B, ~1.73 GiB freed = ~19.85 slots/layer (not +24), +24 would need 2.09 GiB. All pass.

---

## 2. Deliverables

All under `.local/nemochonk-recovery/nemoscratch/`:

| File | SHA-256 | Lines | Description |
|---|---|---|---|
| `strata-compact-scratch.patch` | `49d48b394a35a1ce6cb3a10661e796bca93518e46518c1db089d378700066bb4` | 76 | Compact scratch cap only (helpers + Tmax cap + geometry warnings) |
| `strata-skew-slots.patch` | `a09709f8643181128bc5b4ad512d2ac8560d5a03078c8bb4cbaee9c432c8f3f6` | 233 | Skew allocator only (helpers + allocator + MTP rejection + scope gate + reporting) |
| `strata-scratch-skew-v2.patch` | `bb1552631f6f081c51e4236e9f371f029b88023e6bd2213459d32946fd7cac54` | 310 | Combined (both fixes in one patch) |
| `fixtures/skew_compact_fixtures.py` | `cd99702b4d644ab96de89089c93919f7535eb9284439044ddb7af61b212f5c76` | — | 28 offline fixtures modeling the allocator + cap logic |
| `fixtures/verification-log.txt` | `0446655258551e6a7e2146b48ec9f4181869d62b03e1c8b70be6a10b8b4f4bdf` | — | Fixture output + apply checks + syntax check receipts |

The two patches are **cleanly separable** (disjoint code regions: compact touches the helper block + Tmax cap; skew touches the helper block + slot allocator + reporting). Each can be A/Bed independently.

---

## 3. Verification commands and results

### git apply --check (from `src-pre`)

```bash
cd <L3MS_ROOT>/vendor/strata-nemochonk-ab/src-pre
git apply --check .../strata-compact-scratch.patch                    # CLEAN (rc=0)
git apply --check .../strata-skew-slots.patch                         # CLEAN (rc=0)
git apply --check .../strata-compact-scratch.patch .../strata-skew-slots.patch  # CLEAN (rc=0)
git apply --check .../strata-skew-slots.patch .../strata-compact-scratch.patch  # CLEAN (rc=0)
git apply --check .../strata-scratch-skew-v2.patch                    # CLEAN (rc=0)
```

### nvcc syntax check (CPU-only, no GPU context)

All three variants (compact-only, skew-only, combined) compile with exit 0, zero errors.

### Offline fixtures

```
python3 fixtures/skew_compact_fixtures.py
=== Results: 28 passed, 0 failed ===
```

Covers: S1 budget feasibility (5 fixtures), zero-gain/tie-breaking (5), MTP rejection (2), scope gating (2), compact cap geometry (7), arithmetic verification (3), plus baseline sanity (4).

---

## 4. What still requires build/GPU

- **Full ninja sm_89 build** of each patch and the combined tree (llama-swap active; heavy build prohibited this round). nvcc syntax checks pass but a full link is unverified.
- **Default-off inertness A/B**: load receipts, VRAM, output tokens/logits vs unpatched binary.
- **Compact**: measured VRAM/slots at 512/2048/4096, prefill throughput, teacher-forced top-1/KLD, remainder-cap behavior, WY/register selection, MTP depth/cache behavior at various caps.
- **Skew**: final bytes per GPU, actual placed experts and hit rate on a real `.eprof`, zero/tied/skewed profile behavior on hardware, elastic allocation interaction.
- **S2 validation**: the compact switch remains experimental until teacher-forced top-1/KLD + MTP A/B validate a specific cap geometry. Caps >= 32 that divide the target chunk evenly are the only validated geometries.

---

## 5. Default-off inertness

Both switches are default-off. With neither env var set:
- `nc_compact_prefill_scratch_on()` returns false -> no Tmax cap, no geometry change.
- `nc_skew_slots_on()` returns false -> no allocator runs, `moe_slots` stays uniform, `report_slots` uses the original first-trunk-layer logic.
- The MTP cap block is byte-identical to the original when skew is off.

Static conclusion only; binary A/B still required.
