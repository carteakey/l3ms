> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/takeover-20261220/SUPERVISOR-HANDOFF.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# NemoChonk Wave 10 supervisor handoff

Written: 2026-12-20 18:42:45 UTC  
Workspace: `<L3MS_ROOT>`  
Current objective: measure whether direct reads from pinned host memory improve NemoChonk prefill on the RTX 4070 12 GB.

Path convention: `performance-20261219/...` is relative to `<L3MS_ROOT>/.local/nemochonk-recovery/`. Within Wave 10 sections, `review/`, `receipts/`, `harness/`, and `briefs/` are relative to `<L3MS_ROOT>/.local/nemochonk-recovery/performance-20261219/`.

## 1. Takeover already in progress

Coordinate with the existing takeover. Do not create duplicate workers.

| Task | Assignee | Work | Last known state |
|---|---|---|---|
| `task-015` | `nc-parser` (Codex) | Offline bench-log parser and synthetic fixtures under `takeover-20261220/parser/` | `in_progress`, dispatch `disp-030` |
| `task-036` | `nc-manifest` (Codex) | Offline five-arm command manifest and synthetic tests under `takeover-20261220/manifest/` | `in_progress`, dispatch `disp-025` |

The original Vibe dispatches were abandoned during reassignment:

- `disp-024` for `nemoprefill-design`.
- `disp-027` for `nemoprefill`.

Do not resume those old dispatches. No parser or manifest deliverables existed at 18:42:45 UTC.

Two larger briefs were written but not dispatched by the previous supervisor:

- `briefs/nemo-prefill-bracket-harness.md`
- `briefs/nemo-prefill-quality-harness.md`

The smaller Codex tasks above are the active implementation path. The prefill quality-gate harness still needs an owner after the parser and manifest arrive.

## 2. Read in this order

1. This file.
2. `performance-20261219/review/prefill-bench-final-static.md`. This is the authoritative engine review and bracket addendum.
3. `performance-20261219/PLAN.md`. This contains the full Wave 10 history and probe receipts.
4. `logs/results/nemochonk-20261218/NEXT-PLAN.md` and `WORKER-PLAN-20261219.md`. These describe the older adopted chonk.cpp plan.
5. `review/prefill-direct-static.md`, `review/prefill-counter-fix-static.md`, and `review/prefill-probe-fix-static.md` for the earlier blocking reviews.

The older adopted plan and Wave 10 are separate work lines. Do not treat one as approval for the other.

## 3. Host state at handoff

Recheck every item before acting. The app restarted during the previous session.

- `llama-swap.service` was `active` at 18:42:13 UTC. It had served requests during the day.
- GPU compute showed only `kwin_wayland` at 13 MiB.
- No NemoChonk benchmark or engine process was running.
- MemAvailable was 51,076 MiB.
- `orcherd daemon status` reported `running=false`.
- The old managed Orcherd background process stopped when the app restarted.
- The CPU governor was not rechecked after the restart. Do not assume it is still `performance`.

The router was intentionally paused for earlier experiments, but it is active now after the restart and recent use. Do not stop it or start a GPU job without fresh user confirmation. If the user approves a window, stop the router, verify it is inactive, and preserve that state until the window ends.

The L3MS checkout has many uncommitted changes from other sessions. Preserve all of them. This includes `llama-swap.yaml`, `bench-models/nemochonk-kld.sh`, `logs/results/nemochonk-20261218/NEXT-PLAN.md`, dashboard files, new review documents, `.tmp-qwen-demo/`, and the stray root file shown by `git status -s`. Do not revert, clean, commit, or push them.

## 4. Measured results that are safe to reuse

### Existing engine baselines

These are historical reference points, not fresh controls for the next bracket.

| Configuration | Decode | Prefill | Important caveat |
|---|---:|---:|---|
| Strata OMNI-V4 | 50.17 t/s | 221.9 t/s at labeled pp4096 | About 7 s startup |
| chonk.cpp auto, ub4096 | 29.50 t/s | 658.6 t/s at labeled pp4096 | About 18.5 s startup |
| chonk.cpp pinned, ub4096 | 49.33 t/s | 854.8 t/s at actual 4,325 tokens | 57.4 s startup and only 1,553 MiB minimum RAM |

The pinned chonk.cpp result fails the current 8 GiB RAM floor. Historical prefill labels were not exact token counts. Do not use them as paired controls.

Quality evidence:

- chonk.cpp auto measured mean KLD `0.003345` and top-1 `97.994%`.
- Pinned chonk.cpp quality is unmeasured.
- Strata OMNI-V4 has top-1 `91.61%` only. It is not a candidate KLD pass.

### Decode miss-fetch line is closed

The 12-probe fix2 repeat measured A1 `52.689`, C1 `51.032`, B1 `49.407`, C2 `51.134`, A2 `52.964` t/s. B minus C was negative in 10 of 12 pairs against both controls. B executed 1,822 real fetches, only 0.0922% of lookups.

Stop this decode line at 2 GiB, one eligible layer, and MISS_MAX=1. Do not scale it. Pin-only also showed no reproducible win.

### Direct-prefill probe reproduced a large-work win

The reviewed standalone probe compared direct pinned-arena converter reads with the existing bounce path. Both fresh-process runs passed 209 validation checks per run. Every expert had byte-exact parity.

| Work size | Run 1 speedup | Run 2 speedup | Verdict |
|---|---:|---:|---|
| 4 MiB | 1.25x | 1.41x | Direction repeats, magnitude unstable |
| Exact 2-expert boundary | 1.14x | 1.21x | Direction repeats, magnitude unstable |
| 64 MiB | 2.03x | 1.07x | Not reproduced |
| 256 MiB | 2.01x | 2.05x | Reproduced |
| 1 GiB | 2.20x | 2.04x | Reproduced |

Direct reads reached about 24.2 GB/s in the reproduced large-work cases. The probe used synthetic bytes and standalone per-expert guards. It did not measure end-to-end prefill, real GGUF page-cache behavior, or model quality.

Receipts:

- `receipts/nemo-prefill-probe/run1-{receipt.json,validation.json,console.log,preflight.txt}`
- `receipts/nemo-prefill-probe/run2-{receipt.json,validation.json,console.log,preflight.txt}`
- Validator: `harness/validate_prefill_probe.py`

## 5. Current candidate identity

Recheck all hashes before building or running. Other sessions share these trees.

### Source trees

- Candidate: `<L3MS_ROOT>-wt/nemochonk-prefill-port`
- Preserved fix2 base: `<L3MS_ROOT>-wt/nemochonk-decode-port`
- Base HEAD: `545158e5bb1efe057a134a6117883744731b8b47`
- Base diff SHA-256: `da1adda3e3cf688cf7efd92b1f82da1e20bbc762ca2cc7068f8ddaef180d2552`

The base was unchanged at the last check. The full candidate patch applied cleanly to it.

### Candidate patches

Apply in this order:

1. `nemo-prefill-direct-incremental.patch`, SHA `a5762903fdea4872eafb44da528650b8d83309694e0fd30a66f7f32863fca26e`
2. `wave10-counter-fix-increment.patch`, SHA `f82e401a7c672a9fc34fc3696468df991c6555d7664d8817110ac8dadb95d397`
3. `wave10-bench-receipt-increment.patch`, SHA `9a2cff631b9fd8acc7fa8e90cb786d3c3f0a57eb316e76415247d2cd5630162b`

Full candidate patch versus fix2:

- `wave10-bench-receipt-full-vs-fix2.patch`
- SHA `dad0833db5a813fcaca31f33d7e14a6b6749699ff4873c52fc32b45377451293`

The final independent review verified three-patch composition byte for byte.

### Binaries at last verification

- Candidate engine: `build-prefill-direct/strata-nemochonk`, SHA `36abc9cf61a9de1c6da205e2a97f54f35af43ac75c1aecb2bfe9a836b56d0f5a`
- Candidate unit test: `build-prefill-direct/nc_unit_test`, SHA `815bef23a92c0454c5e0b198f96d6570490200f65598b474010106fd3d172097`
- Reference engine: `vendor/strata-nemochonk-ab/src-pre/build-pre/strata-nemochonk`, SHA `035dbdf0aa47933b3da06ff63af0bbc070ce3ecdad4173ef097b84a75a6a82e4`
- Probe: `<L3MS_ROOT>-wt/nemochonk-prefill-probe/build-prefill-probe/nc_prefill_probe`, SHA `9e81aa0317f6404b4a8a17bfe6785539d7687bca109ffbba2410fd7fa1b4fb87`

The current candidate unit binary has not run yet. An older unit binary passed the native suite, but that pass does not cover SHA `815bef23…`.

## 6. Authoritative bracket design

Use the addendum in `review/prefill-bench-final-static.md`, not the older v1, v2, or uncorrected parts of v3.

### Arms

Run five fresh processes in this order:

1. `ref_start`
2. `matched_pre`
3. `direct`
4. `matched_post`
5. `ref_end`

`direct` must beat both matched controls. Reference arms provide drift context only.

### Command shape

```bash
<binary> --model <MEDIA_ROOT>/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf \
  --bench --pp 2048 --tg 1 --repeats 10 \
  --ctx 2176 --chunk 128 --cuda-graph 0 \
  --vram-reserve-gb 0.375 --cpu-threads 10 --promote 3 \
  --expert-profile <arm_dir>/profile.eprof
```

Do not use `--ctx 2048`. The bench skips pp2048 plus one decode token at that context. Keep MTP and lookup flags off. Set `NC_EPROF_SAVE` unset.

Common environment:

```text
NC_RAW_MMAP_EXPERTS=1
NC_VRAM_TRIM=1
NC_DEVICE_ROUTE=1
NC_EVICT_DENSE_CACHE=1
NC_DECODE_PCIE_FRAC=0
```

Matched and direct arms also use:

```text
NC_PIN_EXPERTS_GB=8
NC_PIN_MODE=alloc
NC_PIN_RAM_FLOOR_GB=8
STRATA_PCIE_COLD_PREFILL=1
NC_GPU_RAW_CONVERT=1
NC_HTTP_MISS_STATS=1
```

Only `direct` adds `NC_PREFILL_DIRECT_PIN=1`. Reference arms leave `NC_HTTP_MISS_STATS` unset.

### Parsing

- Capture stdout and stderr separately.
- The actual stderr marker is `[nc-bench-prefill] pp_n=<n> rep=<r>`.
- `rep` is zero-based.
- Table rows are positional. Row `r` belongs to repeat `r`.
- Discard repeats 0 and 1. Measure repeats 2 through 9.
- Require 10 rows and exactly one correct marker per candidate repeat.
- Reference arms have no markers. Parse their rows positionally.
- Never use table VRAM Hit% or Promotes for prefill counters. Those fields cover decode.

### Counter and memory rules

- `direct` needs nonzero direct experts and bytes in every measured repeat.
- Check `direct_experts + fallback_experts <= cpu_expert_misses`. These are different units. Do not require equality.
- Controls must emit no `[nc-prefill-direct-stats]` line.
- Any direct-launch FAILED receipt aborts the arm.
- Compare `cpu_expert_misses` across matched pre, direct, and matched post for routing identity.
- At 8 GiB, direct experts should be a minority of direct plus fallback. Investigate the reverse.
- Reject any arena clamp. An 8 GiB arena plus the 8 GiB floor needs at least 16 GiB MemAvailable at load.
- Keep MemAvailable at or above 8 GiB at every sample.
- Use a fresh private profile per arm. Record initial and final private hashes. The final hash may change during flush.
- Verify the master profile hash remains unchanged.

### Acceptance and stop rules

- Direct median pp_tps must exceed both matched medians.
- Matched pre versus post must stay within a pre-registered drift threshold.
- Native tests and exact-hash teacher-forced gates must pass first.
- A real `--bench` smoke must verify receipts on versus off and direct off versus on.
- Repeat the full five-arm bracket in a fresh process after any win.
- If 8 GiB is inconclusive, allow one 16 GiB attempt only with safe RAM receipts.
- Stop if 16 GiB is also inconclusive.
- No serving promotion, live config edit, commit, or push is authorized.

## 7. Next actions in order

1. Check `nc-parser` and `nc-manifest` before spawning anything. Check whether the Orcherd daemon needs to restart for doorbell delivery.
2. Review their offline parser and manifest deliverables when they arrive.
3. Assign the remaining prefill quality-gate harness. Use `briefs/nemo-prefill-quality-harness.md` and the final review addendum.
4. Integrate the parser, manifest, and quality gate into one reviewed driver. Run synthetic tests and dry runs only.
5. Ask the user for a specific GPU window because the router is active now.
6. After approval, run the current unit binary SHA `815bef23…`, the real bench smoke, and exact-hash default-off and mechanism teacher-forced gates.
7. Run the five-arm bracket only after all gates pass. Save raw stdout, stderr, profiles, RAM, I/O, and hash receipts.
8. Append the verdict to `performance-20261219/PLAN.md` and update the scratchpad.

## 8. Older adopted plan status

The older `WORKER-PLAN-20261219.md` is a separate chonk.cpp work line.

- Wave 1 audits completed and passed supervisor review.
- Wave 2 tasks `task-025` and `task-033` are marked completed.
- Outputs exist under `.local/nemochonk-recovery/next-20261219/bench/` and `quality/`.
- No independent `review/verdict.md` was found at handoff. Verify whether that review is still required.
- Wave 3, the existing-chonk.cpp GPU window, was not approved.

Do not conflate that Wave 3 window with the Wave 10 direct-prefill bracket. Ask the user which work line to prioritize if both become ready.

## 9. Other open items

- Old task `task-011` remains marked `in_progress` for wave-8 `nemoport`. Verify its real state before cleanup.
- Gate `gate-28093b471b74` concerns shared adastrata core headers. It is unrelated to the immediate prefill bracket. Do not resolve it accidentally.
- Blog and documentation work is outside this handoff. Preserve existing drafts and uncommitted edits. Do not publish.

## 10. Bottom line

The direct-prefill mechanism has a reproduced standalone large-work win. The current engine has a reviewed exact-bench design but has not passed its latest native or model gates. The immediate work is offline parser, manifest, and quality-harness integration. No full-model bracket is ready to run yet.
