> Sanitized archive of `.local/nemochonk-recovery/replay-20261221/neon-slru/README.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Opt-In Segmented LRU (SLRU) for Single-GPU Native MXFP4 Strata (`NC_SLRU=1`)

## 1. Audit of Current Eviction & Promotion Paths (`split-src/engine/src/nemochonk`)

Verified all eviction, promotion, slot-assignment, and `.eprof` paths in `nc_engine.hpp` and `nc_engine.cu`:

| Path | Location | Current Behavior | Why It Hurts on 73–75 VRAM Slots |
|---|---|---|---|
| Initial slot seeding | `nc_engine.hpp:410-415`, `nc_engine.cu:2414` | All `vram_slots` start with flat `slot_last_use[s] = 1`, `lru_clock = 1`. | With `.eprof`, `slot 0` (hottest expert) has identical priority to `slot 74`, and strict `<` scans `sl = 0..74` so **`slot 0` is evicted first** if idle briefly. |
| Hit update | `nc_engine.cu:2945, 3048` | Flat `slot_last_use[slot] = ++lru_clock`. | No distinction between a one-hit newly promoted expert and a 50-hit core decode expert. |
| Victim selection | `nc_engine.cu:3597-3615` | Flat minimum `slot_last_use[sl] <= safe_ts_cap` across all slots. | Prefill chunks (`MAX_PROMO_BATCH = 6`) or topic bursts evict the decode hot working set. |
| Promotion commit | `nc_engine.cu:2789, 1336` | Stamps `slot_last_use[sl] = ++lru_clock`. | Freshly promoted cold experts outrank all older hot experts immediately. |
| `.eprof` histogram | `nc_engine.cu:2940, 3043` | `m.profile_hits[e]++` runs in both `T == 1` and `T > 1` (prefill). | Saved `.eprof` files are dominated by prompt tokens rather than generation routing. |
| `NC_DEVICE_ROUTE=1` eviction | `nc_engine.cu:3617-3619` | Clears host `m.expert_to_slot[old_e] = -1`, **never clears GPU `m.d_slot[old_e]`**. | **Latent correctness bug in baseline:** after any eviction under `NC_DEVICE_ROUTE=1`, re-selecting `old_e` on `T == 1` executes the overwritten `victim_slot` on GPU *and* computes `old_e` on CPU! |

## 2. SLRU Design (`slru-mxfp4.patch`)

Everything is strictly opt-in and **default OFF (`NC_SLRU=0`)**. When unset/0, zero eviction, routing, JSON, or stderr behavior changes.

### Environment Switches
- **`NC_SLRU=1`** *(default `0`)*: Enables 2-segment SLRU (`NcSlruState`) on single-GPU (`gpus.size() == 1`, no peer), native MXFP4 (`!is_kquant && fmt == MXFP4`), dynamic-promotion (`!pinned_mxfp4_no_host && vram_slots >= 2`) MoE layers.
- **`NC_SLRU_PROT_PCT=<1..95>`** *(default `75`)*: Target percentage of `vram_slots` for the **Protected** segment (`prot_cap = clamp(round(vram_slots * pct / 100), 1, vram_slots - 1)`). On 75 slots: **56 protected + 19 probationary** (on 73 slots: **55 + 18**).
- **`NC_SLRU_PREFILL_GRAD=1`** *(default `0`)*: When `0`, prefill scans (`T > 6`) update `slot_last_use` and hit counters without graduating probationary experts into Protected, keeping the decode working set immune to prefill scans. Set `1` to allow prefill graduations.
- **`NC_EPROF_DECODE_ONLY=1`** *(default `0`)*: Companion opt-in switch so `m.profile_hits[e]++` counts `T == 1` decode tokens only when calibrating generation `.eprof` files via `NC_EPROF_SAVE=...`.
- **`NC_PROMOTE_ADMIT_ON_MISS=1`** *(existing env, now also honored at `T == 1` when `NC_SLRU=1`)*: Allows testing textbook SLRU (admit on 1st miss into Probationary, graduate on 2nd hit into Protected) without thrashing Protected.

### Policy Semantics (`NcSlruState` in `nc_engine.hpp`)
1. **Load seeding (`init`):**
   - With `.eprof` (`hot_counts != nullptr`): top `prot_cap` slots (`0 .. prot_cap-1`) start **PROTECTED** (`slot_protected = 1`); slots `prot_cap .. vram_slots-1` start **PROBATIONARY** (`slot_protected = 0`). Initial timestamps are monotonic (`slot_last_use[s] = vram_slots - s`, `lru_clock = vram_slots`) so coldest `.eprof` ranks are evicted first.
   - Without `.eprof`: all slots start **PROBATIONARY** (`prot_count = 0`); real hits graduate hot experts into Protected.
2. **Cache hit (`on_hit`):**
   - **Protected hit:** refresh `slot_last_use[slot] = ++lru_clock`, `slru_prot_hits++`.
   - **Probationary hit:** `slru_prob_hits++`. If `allow_graduate` (`T <= 6` or `NC_SLRU_PREFILL_GRAD=1`): graduate to Protected (`slru_graduations++`). If Protected is full (`prot_count == prot_cap`), demote the oldest Protected slot to **MRU of Probationary** (`slot_protected[dem] = 0`, `slot_last_use[dem] = ++lru_clock`, `slru_demotions++`) for a second chance.
3. **Victim selection (`pick_victim`):**
   - Empty unclaimed slot first; otherwise oldest **PROBATIONARY** slot with `slot_last_use[sl] <= safe_ts_cap` (`slru_prob_evictions++`).
   - If all probationary slots are hotter than `safe_ts_cap`, returns `-1` (`slru_promo_skipped_hot++`) and skips the promotion rather than evicting a Protected expert.
4. **Promotion commit (`on_commit`):** Newly promoted experts enter **PROBATIONARY** (`slot_protected[sl] = 0`, `slot_last_use[sl] = ++lru_clock`); they must earn a VRAM hit to reach Protected.
5. **Output preservation under `NC_DEVICE_ROUTE=1`:** When `m.slru.active && m.d_slot != nullptr`, eviction clears `m.d_slot[old_e] = -1` on `g.stream` before the next decode step (and `sync_elastic_moe_slots` / `drain_elastic_gpu` keep `d_slot` synchronized too).
   - *Recommendation for supervisor:* consider landing the 4-line `m.d_slot[old_e] = -1` invalidation on baseline (`NC_SLRU=0`) separately so `NC_DEVICE_ROUTE=1` + `--promote > 0` never has stale device slots on either arm!

## 3. Exact Counters & Validation Recipe

### Startup Verification (stderr)
When `NC_SLRU=1`, confirm load logs print:
```text
[nc] NC_SLRU=1: active on 28/28 MoE layers (prot=56/75 slots, prot_pct=75%, prefill_grad=0, eprof_seeded=1, admit_on_miss=0)
```
When `NC_SLRU=0` (or unset), confirm neither `[nc] NC_SLRU=1` nor `[nc-slru]` appears.

### Per-Request / Per-Bench Counters (stderr)
Printed automatically after `[nc-http]` (HTTP server) and after bench/oneshot summaries (`nc_main.cpp`) ONLY when SLRU counters are non-zero:
```text
[nc-slru] #N lookups=... vram_hits=... cpu_misses=... promos=... prot_hits=... prob_hits=... grad=... demote=... prob_evict=... skip_hot=...
```
**Key invariant checks per request:**
- `vram_hits == prot_hits + prob_hits` (single-GPU, `peer_expert_hits == 0`)
- `lookups == vram_hits + cpu_misses`
- Primary success metric: **lower `cpu_misses` (higher `vram_hits / lookups`)** at identical `vram_slots` across multi-turn decode + prompt-prefill workloads, with `skip_hot` small relative to `prob_evict`.

## 4. Build, Unit Test & ABBA Verification Commands (for Supervisor `t14w`)

### Step 1 — Apply to an isolated copy of `split-src`
```bash
patch -p1 -d <isolated-split-src-copy> < .local/nemochonk-recovery/replay-20261221/neon-slru/slru-mxfp4.patch
```

### Step 2 — Build (`sm_89`, Release) and run unit tests
```bash
cmake -G Ninja -S <isolated-split-src-copy>/engine/src/nemochonk -B <build-dir> \
  -DCMAKE_CUDA_ARCHITECTURES=89 -DCMAKE_BUILD_TYPE=Release
cmake --build <build-dir> -j4 --target strata-nemochonk nc_unit_test
<build-dir>/nc_unit_test
```
Confirm:
- `test_slru[eprof-seed]: prot=56/75 first_victim=74 (PASS)`
- `test_slru[invariants]: grad=57 dem=1 skip=1 shrink_prot=30/30 (PASS)`
- `test_slru[trace-75of512]: flat_lru_misses=... slru_misses=... delta=-...% (PASS)`
- `ALL UNIT TESTS: PASS`

### Step 3 — Single-binary off/on/off decode ABBA (RTX 4070 12 GB, native MXFP4)
Use the **same binary**, fresh cloned copy of the frozen `.eprof` per arm, `NC_RAW_MMAP_EXPERTS=1`, `--cuda-graph 1`, `--cpu-threads 10`, `--chunk 128`, `--promote 3`, matched `read_bytes`:
1. **Control (off before):** `NC_SLRU=0`
2. **Candidate A (SLRU default):** `NC_SLRU=1 NC_SLRU_PROT_PCT=75`
3. **Candidate B (SLRU + 1st-miss probationary admission):** `NC_SLRU=1 NC_SLRU_PROT_PCT=75 NC_PROMOTE_ADMIT_ON_MISS=1`
4. **Control (off after):** `NC_SLRU=0`

Compare per-probe `cpu_misses`, `vram_hit_pct`, `promos`, `read_bytes`, and `tg` tok/s across both:
- Warm steady decode probes (6 warm-ups + 6×384-token probes), and
- Mixed prompt-prefill + decode turns (e.g. 2K prompt -> 384-token reply repeated across distinct topics, where flat LRU thrashing is strongest).

### Step 4 — Generation-only `.eprof` calibration (optional follow-up)
```bash
NC_EPROF_DECODE_ONLY=1 NC_EPROF_SAVE=<new-gen-only.eprof> NC_EPROF_SAVE_EVERY=1 ...
```
Compare `eprof_seeded=1` with the existing mixed `.eprof` vs a generation-only `.eprof` under `NC_SLRU=1`.

### Step 5 — Output preservation / Quality gate
- Run teacher-forced top-1 / KLD on identical token IDs (`NC_SLRU=0` vs `NC_SLRU=1` vs same-GGUF `llama.cpp` f16 KV reference).
- If testing with `NC_DEVICE_ROUTE=1`, note the baseline stale-`d_slot` eviction bug above — compare `NC_SLRU=1 NC_DEVICE_ROUTE=1` against `NC_DEVICE_ROUTE=0` to verify `d_slot` invalidation keeps outputs matching!
