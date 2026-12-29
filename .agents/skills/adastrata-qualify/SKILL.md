---
name: adastrata-qualify
description: Qualify carteakey/adastrata candidate builds (strata, strata-poly, strata-nemochonk) on the RTX 4070 12 GB with clean sm_89 builds, hardware profile checks, private-router bracketed benchmarks, full-vocabulary teacher-forced quality gates, and per-model promotion or rollback. Use when qualifying develop or a candidate branch before promoting any target into L3MS serving.
---

# adastrata Qualification & Promotion Workflow

Coordinate clean builds, RTX 4070 compatibility checks, private-router bracketed benchmarks, full-vocabulary quality gates, and single-model promotion/rollback for `carteakey/adastrata`.

Single sources of truth:
- Consolidation, branch/archive rollback, and acceptance gates: [`docs/adastrata-consolidation.md`](../../../docs/adastrata-consolidation.md)
- Fork fix inventory & open gates: `vendor/adastrata-integration/docs/ADA_FIXES.md`
- Served binaries and lineage: [`docs/engine-map.md`](../../../docs/engine-map.md)
- Benchmark hygiene and CPU power gate: [`docs/bench-runbook.md`](../../../docs/bench-runbook.md)
- Closing checklist after promotion: `.agents/skills/finish-change/SKILL.md`

## Non-Negotiable Gates

1. **Independent per-model qualification:** qualify and promote one target at a time (`qwen38`, `inkling`, or `nemochonk`). Never bundle serving switches across models. Keep external `qwen4` (`vendor/strata-q4-next`) and `glimmer` (`vendor/strata-glimmer`) packages untouched by source builds.
2. **Never use the shared router for qualification runs:** always claim the GPU with `maintenance/gpu-slot.sh run --router-down --who NAME --why REASON -- ...` and start a private router on `127.0.0.1:18080` (engine on `127.0.0.1:18089`).
3. **Never promote on speed or top-64 agreement alone:** require full-vocabulary teacher-forced top-1 and KLD on identical token IDs, a repeated reference noise floor, and individual one-switch-off ablations for bundled changes. Pass bar: accuracy within one binomial standard error and KLD well below `0.013` (`q8_0`-KV yardstick).
4. **Preserve rollback:** keep `polystrata-lean`, `archive/2026-12-29/*` tags, previous binaries, paired Python controls, configs, and expert profiles intact until the new target is verified live.

## Workflow

### Step 1: Clean Build, Patch Check, and Interface Parity

```bash
A=vendor/adastrata-integration
"$A/tools/check-patches.sh"
python3 -m unittest discover -s "$A/tools" -p 'test_ada_profile.py'
python3 -m unittest discover -s "$A/tools" -p 'test_upstream_tools.py'
export PATH="/opt/cuda/bin:$PATH"
JOBS=4 NCX_BUILD_TESTS=ON "$A/tools/build-ada.sh"
```

Verify every target being qualified:
- `cuobjdump --list-elf` reports `sm_89` only.
- `--help` options match the serving binary's schema (`logs/results/adastrata-integration-20261229/interfaces.py` for comparison).
- For `nemochonk`, run `build-ncx/ncx_cpu_expert_test` (1 and 8 threads) and `build-ncx/ncx_vision_test`, and confirm paired `ncx` Python control + chat template compatibility (`dc2dbe2d1` `[IMG]` marker).
- Validate each served control JSON against hardware rules:
  ```bash
  python3 "$A/tools/ada_profile.py" qwen38 vendor/polystrata-lean/strata-ud-iq2_xs-ple_q8.json
  python3 "$A/tools/ada_profile.py" inkling vendor/polystrata-lean/polystrata-inkling2-iq3s-256k.json
  python3 "$A/tools/ada_profile.py" nemochonk vendor/strata-ncx-0244/strata-nemochonk-iq3s-vision.json
  ```

**Done when:** Clean `sm_89` binaries, unit tests, patch check, interface check, and `ada_profile.py` all pass while live serving binaries remain untouched.

### Step 2: Preflight and Arm Isolation

Before claiming the GPU:
- Gate CPU governor: `maintenance/cpu-power-state.sh check` (must be `performance`).
- Check host RAM: `free -m` available >= `12 GiB` (or the model's higher requirement) and check `zramctl`; mark any RAM-starved run `void`.
- Check GPU queue: `maintenance/gpu-slot.sh status`.
- Prepare fresh isolated arm directories via `tools/ada_profile.py <profile> <control_json> --arm <dir> [--candidate]` so writable `--expert-profile` files, logs, and ports never collide with live configs. Keep experimental flags (such as `--experiment memory` on NemoChonk) **off** during source comparisons.

**Done when:** Preflight passes, `bench-models/bench-env.sh` frontmatter is captured, and arm directories are isolated.

### Step 3: Bracketed Private-Router Benchmarks & Functional Checks

Run `live -> candidate -> live` with unchanged serving settings under `maintenance/gpu-slot.sh --router-down`:

```bash
D=logs/results/adastrata-integration-20261229
out=$(mktemp -d)
PROFILE=inkling OUT_DIR="$out" .agents/skills/adastrata-cherry-pick/scripts/bench_ada.sh > "$out/run.log"
grep '^{' "$out/run.log" > "$out/arms.jsonl"
python3 "$D/summarize.py" "$out/arms.jsonl"
```

Use `ADA_DIR` for an alternate build checkout, `CONTROL_JSON` for an alternate baseline, and `CANDIDATE_EXPERIMENT=<name>` (matching an entry under `experiments` in `profiles/rtx4070-12gb/<model>.json`) only when qualifying an opt-in experiment independently of clean source comparisons. Always run with `DRY_RUN=1` and a fresh output directory first to validate all three private configs and verify the printed executable paths and environment keys before claiming the GPU.

Identical source binaries (including copies) stop before GPU acquisition. A switch-only experiment must use the same executable bytes and change the effective environment. To repeat an old bracket after promotion, supply its pre-promotion control JSON explicitly.

Verify every required signal:
- `PCIe probe >= 20 GB/s` (warm the link for 1.5 s via `link.py`; flag cold-link failures explicitly).
- `TG_WARMUP=6`, `TG_PROBES=4`, steady-state mean and spread (bracketing controls must agree within tier spread, ~2–3 t/s, or repeat the ladder).
- Startup time, TTFT, long-context recall (20K+ / 116K), cache reuse, peak/min free VRAM (zero `#2065` warnings where baseline has none), and `/proc/<pid>/io read_bytes` (no SSD spill).
- Model-specific functional checks where supported:
  - **Qwen3.8:** `--ple-gguf` NVMe mmap load, long recall, reasoning smoke (`max_tokens >= 64`).
  - **Inkling:** `drafts accepted > 0`, `STRATA_POLY_ASYNC_RETURN=0`, multi-piece prompt check if `Engine::cover()` changed, cold-link retry check (`probe-gpu.sh`).
  - **NemoChonk:** response hash/tool checks, GPU vision encoder finite tokens, **GPU-vision STOP cancellation** + follow-up recovery (not CPU-vision only).

**Done when:** Paired controls agree, candidate matches or beats controls with no functional or VRAM regression, and raw logs are saved under `logs/results/<name>-<date>/`.

### Step 4: Full-Vocabulary Quality Gate & Ablations

Run teacher-forced top-1 and full-vocabulary KLD on identical token IDs:
- **Reference:** same-GGUF `llama.cpp` f16 KV (`bench-models/qwen4-strata-kld.sh` / `bench-models/qwen38-kld-ref.sh`), or full-vocabulary serving reference (`bench-models/inkling-quality-run.sh`) where no same-quant `llama.cpp` exists.
- **NemoChonk:** use the previous serving revision plus only the full-logit exporter. Verify the actual KV receipt. ncx supports `bf16`, `q8_0` and `q4_0`. Older builds silently ignore `fp16`. Follow [the independent run](../../../logs/results/nemo-independent-20261229/README.md).
- **Required arms:** reference repeat (noise floor), candidate, and one-switch-off ablation arms whenever the candidate bundles multiple kernel or policy changes.
- Top-64 logprob agreement alone (e.g. `golden.py`) is a fast sanity screen and does **not** close this gate.
- Record `logs/results/<name>-<date>/{README.md,kld.jsonl}` with `profile`, reference, noise floor, and ablation results.

**Done when:** Full-vocab KLD is well below `0.013` and top-1 accuracy is within one binomial standard error of the reference (or any delta is isolated by ablation and explicitly rejected).

### Step 5: Per-Model Promotion (or Hold) and Rollback Readiness

If any gate fails or remains open, **hold the target on `develop`**, record the exact open gates in `docs/ADA_FIXES.md` and the model's internal doc, and leave serving unchanged.

To promote a qualified target:
1. Snapshot `llama-swap.yaml` to `.local/backups/llama-swap.yaml.bak-$(date +%Y%m%d-%H%M%S)` and snapshot the serving JSON.
2. Stage the verified executable with `python3 .agents/skills/adastrata-cherry-pick/scripts/pin_ada.py /path/to/qualified/binary` from the serving root. Match its directory digest to the tested SHA-256. Use the printed release path in the target config and its benchmark mirror in `bench-models/` and `maintenance/configs/strata/`.
3. Regenerate and validate schemas and configs:
   ```bash
   python3 maintenance/gen-serve-schema.py
   python3 maintenance/gen-serve-schema.py --check
   python3 maintenance/check-serving-configs.py --local-paths
   ```
4. Restart `llama-swap.service` cleanly (never `kill -HUP` while a model holds `:8089`) and smoke-test:
   ```bash
   systemctl --user restart llama-swap.service
   maintenance/l3ms-ctl.sh wake <profile>
   maintenance/l3ms-ctl.sh smoke <profile>
   maintenance/l3ms-ctl.sh ui-check
   ```
5. Complete `.agents/skills/finish-change/SKILL.md` (model page, `docs/engine-map.md`, `docs/adastrata-consolidation.md`, `docs/ADA_FIXES.md` including its `Rollback and archives` `Status` column, `CHANGELOG.md`, dashboard, clients).

If a candidate or experiment is rejected instead of promoted, tag its tip (`cand/YYYY-MM-DD/<name>` or `archive/YYYY-MM-DD/<name>`) rather than keeping extra GitHub branches, scaffold and verify the 5-part report with `python3 maintenance/experiment-report.py init ...` and `check ... --model <model> --adastrata` (updating `docs/<model>-internal.md` and `docs/ADA_FIXES.md` `Rejected` / `Not carried`), and clean up the temporary worktree.

**Rollback on any live failure:** restore the previous binary, paired Python control, config JSON, and `llama-swap.yaml` together (leaving the original expert profile intact), restart `llama-swap.service`, and verify `health` + `smoke`. For archived builds, recover via `git fetch origin tag archive/2026-12-29/<name>` in a separate worktree.
