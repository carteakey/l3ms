# TODO

Committed work is tracked as GitHub Issues on `carteakey/l3ms`, which is
authoritative. This file is the in-repo forward index that mirrors the open
issues, plus speculative or research notes that are deliberately not issues.
Linear was retired as the tracker on 2026-11-07; the eight `migrated-from-linear`
issues are the only surviving tickets from it, and `CAR-*` identifiers in older
notes are historical references. See the
[simplification plan](docs/migration/simplification-plan.md),
[migration status](docs/migration/status.md), and
[caller audit](docs/migration/upstream-first-audit.md) for scope and evidence.

## Monorepo: next work

- [x] Native decision-image check: d3 and Clef text and image cases pass through
  isolated v265 `/v1/systemone` (sanity cases, not quality evaluation).
- [x] Comfy scoped cancellation and a learned Krea CUDA graph pass through the
  opt-in v265 router recipe ([live receipts](docs/migration/live-port-acceptance.md)).
- [x] Blender root CLI CPU render passes. Open: clean GUI shutdown
  ([Blender record](docs/migration/blender-acceptance.md)).
- [x] Live language → CUDA speech → language continuation passed in the approved
  window; service and model restored.
- [x] llama-swap owns language, embeddings, decisions, speech (`audiocpp_auto`)
  and images (`comfyui_auto`); a full chat → Breeze on CUDA → ComfyUI → chat cycle
  passed on the live router ([evidence](docs/migration/media-through-llama-swap.md)).
- [x] Sibling repos `l2m2` and `l3ds` imported, repointed and moved to
  `~/repos/_retired/` ([record](docs/migration/sibling-retirement.md)).

## Remaining full-port acceptance gates

- [ ] ([#22](https://github.com/carteakey/l3ms/issues/22)) Verify HeartMuLa and H3 audio through the root CLI and `audiocpp_auto`
  with real weights; then verify language-model return. HTTP fixtures are not
  real-model acceptance. H3 video was removed from the root workbench.
  Blocked on this host (checked 2026-10-15): neither `~/models/media/HeartMuLa-GGUF`
  nor the H3 package is installed (the media root holds Breeze, FLUX and Qwen-Image
  only) and the NAS archive mount is unavailable. Nothing was downloaded; reinstall
  or restore the weights, then run the same four-step check used for Breeze
  (CLI run, decode the artifact, restore the language model, confirm no engine
  process remains).
- [ ] ([#23](https://github.com/carteakey/l3ms/issues/23)) Verify LTX and YuE2 ComfyUI workflow outputs with real weights;
  decode each artifact and retain settings/logs. Both share the existing ComfyUI
  engine; separate Python runtimes are not workbench prerequisites.
  Blocked on this host (checked 2026-10-15): no LTX or YuE2 weights exist under
  `~/models` or ComfyUI's model tree, and `/home` is 97% full (15 GB free), so
  they cannot be installed here without freeing space first.
  Do not call the full port complete until these advertised paths pass.

Optional follow-ups:
- [x] Decision (2026-10-15): keep the idle-GPU guard for Blender headless work.
  The wrapper runs arbitrary user Python, so the scene, not L3MS, picks the render
  backend; the guard is what keeps that from colliding with the router's VRAM. Revisit
  only if Blender is pinned to CPU in the wrapper itself.
- [ ] ([#24](https://github.com/carteakey/l3ms/issues/24)) Blender headless acceptance (the only profile still using the idle-GPU
  window) remains separate from the shared-engine workbench. Do not expand direct-script orchestration to fill
  unsupported model gaps by default; narrow the supported scope instead.
- [ ] ([#26](https://github.com/carteakey/l3ms/issues/26)) Finish source consolidation after shared-engine acceptance: keep one
  product/UI/config/history, relocate still-needed toolkit modules, audit callers
  before retiring standalone compatibility entry points. A folder rename alone
  is not runtime integration. Do not delete model/runtime data with source cleanup.
- [ ] ([#25](https://github.com/carteakey/l3ms/issues/25)) Measure `qwen38-flash-next-plat-abliterated-vision` so it can join the
  ranking; until then the site lists it as not measured.
- [ ] ([#30](https://github.com/carteakey/l3ms/issues/30)) Delete `~/repos/_retired/` once you are satisfied; history is bundled in
  `~/repos/_backups/siblings-20261015/`.
- [ ] ([#28](https://github.com/carteakey/l3ms/issues/28)) Comprehensive accessibility checks; the site already passes real
  desktop/mobile keyboard, focus and overflow checks
  ([browser record](docs/migration/site-browser-acceptance.md)).
- [ ] ([#27](https://github.com/carteakey/l3ms/issues/27)) Audit the exact outgoing history/export, endpoints, host paths, secrets and
  large files before publication. Publication remains **NO-GO**; no push or
  history rewrite without authorization.

## Strata tuning (plat tier)

Filed 2026-11-07 from `docs/strata-perf-next-steps-2026-10.md`. The blocking `kv_grow`
ladder ([#13](https://github.com/carteakey/l3ms/issues/13)) verified 2026-10-28 and is
closed; warm-up separation is now standard bench hygiene (see `docs/bench-runbook.md`).

- [#14](https://github.com/carteakey/l3ms/issues/14) Build an expert-cache-stable identity instrument (p0)
- [#15](https://github.com/carteakey/l3ms/issues/15) Quality-gate `STRATA_ROUTE_PRIOR=1.5` before serving (p0)
- [#16](https://github.com/carteakey/l3ms/issues/16) Build an expert profile from real traffic (p0)
- [#19](https://github.com/carteakey/l3ms/issues/19) Reserve huge pages for the expert arena (p1)
- [#20](https://github.com/carteakey/l3ms/issues/20) Re-slice `strata-lean` onto upstream v0.2.x (p2)
- [#21](https://github.com/carteakey/l3ms/issues/21) Batching, only if two clients ever run at once (p3)
- [#31](https://github.com/carteakey/l3ms/issues/31) Verify and quality-gate `STRATA_ADAPT_FETCH` on the 4070 (p0)
- [#32](https://github.com/carteakey/l3ms/issues/32) Port the 0.2.11 server tool-call and conversation-slot fixes (p1)
- [#36](https://github.com/carteakey/l3ms/issues/36) Evaluate the DFlash2 drafter on the 4070 (p3)

Filed 2026-11-09 from the v0.2.12 intake: the CPU prefill share limit (3,072) and
`STRATA_ADAPT_FETCH=1` are served; the re-slice is a reference arm, not served.

## Qwen4-35B-A3B (Strata q4)

From the 2026-12-04 eval (`logs/results/eval-20261204.log`), tracked in GitHub Issues:

- [#38](https://github.com/carteakey/l3ms/issues/38) Fix the Loop tier's VRAM config (`qwen4-35b-a3b-loop`), then re-run its eval.
- [#36](https://github.com/carteakey/l3ms/issues/36) Re-run the direct DFlash 2 test (`bench-models/bench-qwen4-dflash2-direct.sh`) if it has not run yet.

## Serving stability

- [#33](https://github.com/carteakey/l3ms/issues/33) The CPU governor resets to `powersave` on resume (p1)
- [#41](https://github.com/carteakey/l3ms/issues/41) Stop one llama.cpp symlink moving five tiers at once (p1)
- [#42](https://github.com/carteakey/l3ms/issues/42) One shared heavy-job slot: lock, RAM gate, GPU owner check (p1)
- [#43](https://github.com/carteakey/l3ms/issues/43) Promote-build gate that needs a speed row and a quality row (p2)
- [#45](https://github.com/carteakey/l3ms/issues/45) Ask upstream for logits on the batched path so Strata gets a real KLD (p2)

## Colab burst lane

- [#37](https://github.com/carteakey/l3ms/issues/37) Phase 0-3: fine-tuning, bigger-model evals, llama-swap backup endpoint on the
  Ultra + Pro Colab accounts ([plan](docs/colab-burst-lane.md)).

## Docs and publication

- [#34](https://github.com/carteakey/l3ms/issues/34) Add a prefill chart to the Strata post (p2)
- [#35](https://github.com/carteakey/l3ms/issues/35) Bring the self-tuning post up to the l3ms mirror and fix the bit-identical claim (p1)

## Workbench

- [#48](https://github.com/carteakey/l3ms/issues/48) Overview engines line: build, upstream distance, unchecked (p3)
- [#29](https://github.com/carteakey/l3ms/issues/29) Reconcile crate version, changelog and
  tags: crate, changelog and tags now agree (`v0.8.0`, `v1.0.0` tagged retroactively; `v1.2.0`
  cut 2026-12-10); remaining: de-duplicate repeated `Added`/`Changed`/`Fixed` headings.

## Reproducibility & reliability cycle (2026-12-14 review)

Curated from [REPO-REVIEW.md](REPO-REVIEW.md) into milestone
`Reproducibility & reliability cycle`:

- [#50](https://github.com/carteakey/l3ms/issues/50) Fix router reload preload race and surface config rollback failures (p0)
- [#51](https://github.com/carteakey/l3ms/issues/51) Resolve served profiles once to eliminate YAML, benchmark, and dashboard drift (p0)
- [#52](https://github.com/carteakey/l3ms/issues/52) Consolidate all heavy GPU harnesses onto `require_heavy_slot` and add self-test to CI (p1)
- [#53](https://github.com/carteakey/l3ms/issues/53) Fingerprint quality and speed results to detect stale or regressed profiles (p1)
- [#54](https://github.com/carteakey/l3ms/issues/54) Extract Chat state ownership out of `src/app.rs` (p1)
- [#55](https://github.com/carteakey/l3ms/issues/55) Refresh `README.md` with current stack metrics, VRAM table, and 5-minute onboarding (p2)
- [#56](https://github.com/carteakey/l3ms/issues/56) Separate supported harnesses from experimental one-off scripts (p2)

## Retired prototype scope

The branch-added managed session, daemon/worker, private-engine transport,
duplicate chat dispatch, retained-ID coordinator clients and the resident
pause/restore handoff were all removed in the 2026-10-15 upstream-first
reduction. None is a pending task. Older status entries and
`docs/migration/history/` are historical evidence, not a plan to revive them.

## Speculative / research

- A native Rust/GPUI frontend remains optional and separate from the CLI. Only
  consider a bounded read-only prototype after full-port acceptance; preserve
  keyboard parity before replacing any existing UI.
- Investigate `l3ms doctor` diagnostic subcommand (missing weights, broken symlinks, invalid configs, build drift, hardware prerequisites). Evidence: [REPO-REVIEW.md](REPO-REVIEW.md). Decide: scope boundary vs existing `maintenance/check-serving-configs.py` and `l3ms-ctl.sh`.
- Investigate pre-launch VRAM planner (model + context + KV fit estimator). Evidence: [REPO-REVIEW.md](REPO-REVIEW.md). Decide: estimator accuracy requirements across Strata dynamic expert caching vs `llama.cpp --fit`.
- Investigate `l3ms experiment run/compare/reproduce` + `l3ms promote --dry-run` CLI workflow and side-by-side TUI experiment comparison view. Evidence: [REPO-REVIEW.md](REPO-REVIEW.md). Decide: exact CLI/UI contract once [#53](https://github.com/carteakey/l3ms/issues/53) stabilizes the result fingerprint schema.
- Investigate automatic regression detection after engine refreshes (throughput, TTFT, quality, RAM, VRAM). Evidence: [REPO-REVIEW.md](REPO-REVIEW.md). Decide: baseline selection and noise-floor thresholds after [#53](https://github.com/carteakey/l3ms/issues/53) and [#43](https://github.com/carteakey/l3ms/issues/43).
- Investigate portable runtime manifests for reconstructing an installation on another host. Evidence: [REPO-REVIEW.md](REPO-REVIEW.md). Decide: which host-specific paths vs engine build steps should be declarative.
- Investigate workload-based model selector (coding, reasoning, vision, long-context recommendations from measured rows). Evidence: [REPO-REVIEW.md](REPO-REVIEW.md). Decide: ranking criteria and handling of unmeasured profiles.
- Investigate subsequent `src/app.rs` state-ownership extractions (`serving`, `catalog`, `experiments`, `resources`). Evidence: [REPO-REVIEW.md](REPO-REVIEW.md). Decide: module boundary conventions after the [#54](https://github.com/carteakey/l3ms/issues/54) Chat slice lands.
- **Basalt-Ada as a 1M-context tier on `sm_89` (surveyed 2026-12-17, parked).** `KurrynDev13/Basalt-Ada` is the Ada fork of upstream `jesdga95/basalt`, rebased on upstream v0.8.0, with a prebuilt `v0.8.0-ada.1-linux-x64` archive (no compile needed; needs driver R580+, CUDA 13, glibc 2.38+; this box is driver 620.85 / CUDA 13.5 / glibc 2.44) and a 12 GB-targeted `Qwen4-35B-A3B-STQ-2.750bpw-12GB.basalt` pack (25.62 GiB, 10.46 GiB experts in VRAM, ~4.5 GiB fixed overhead with DFlash 2). Rejected as a *primary* candidate: at equal context it loses roughly 2x to the served `qwen4-35b-a3b` (240.5 t/s greedy / 229.8 sampled on `qwen4-quick-suite.py`), and the Reddit 79 t/s / 72 t/s @ 215K figures come from a 4070 SUPER + 32 GB spilling 4.9 GiB to NVMe, so they are not a like-for-like reference. Also already covered here: no-SHA-gate pack freedom (solved via `qwen38-flash-next-plat-abliterated`), dynamic vision (`qwen4-35b-a3b-vision`, Gemma 4 at 101 t/s), DFlash 2 / MTP drafting. **The only capability not obtainable elsewhere is native 1M context on a 12 GB card with elastic KV plus hybrid `k8v4` / `--kv-resident`**, which is speculative until a workload needs past 256K. Precondition before any download or serving change: measure steady decode on the existing tier at 128K / 200K / 215K, since `bench-models/bench_strata_long_horizon.py` stops at 60K and is hardcoded to the `strata` model on `:8080`, so it has never been measured and the castle loop peaked at 215K (inside the current 256K K8V4 ceiling). Pack must land on `/mnt/media` (124 G free; `/mnt/dev` 13 G, `/home` 25 G). Pin the tag rather than tracking `main` (0.7.2 -> 0.7.3 -> 0.8.0 rebases inside one week). Side fix when this is picked up: `docs/inkling-2-mini-optimization.md:95` still states Basalt hard-aborts on anything older than Blackwell, which upstream did but this fork deliberately lifts.

## Agent environment & guardrails (2026-11-25 retro)

Implemented from [docs/retro-2026-11-25.md](docs/retro-2026-11-25.md):

- [x] Trim `AGENTS.md` from `31.7 KB` to `8.6 KB` (`70` lines; disclosed Qwen3.8 / Inkling 2 Mini sweep history into `docs/`, documented `restart` vs `SIGHUP` on port `8089`, added `~/repos/homelabbr/wiki/` pointer).
- [x] Fix `.agents/skills/model-inventory-manager/scripts/audit_models.py` multi-shard GGUF protection (all `UD-IQ2_XS` shards now `ACTIVE`) and replace stale `/run/media/kchauhan/Games/models` with `/mnt/media/models` (unit-tested in `maintenance/test_serving_guardrails.py`).
- [x] Add stdlib-only `maintenance/check-serving-configs.py` (wired into `.github/workflows/rust.yml`) validating `llama-swap.yaml` `--host 0.0.0.0` / `${inference_port}`, Strata/PolyStrata `allowed_hosts`, and `bench-models/*.sh` syntax.
- [x] Add `maintenance/l3ms-ctl.sh` (`health`, `models`, `wake`, `smoke`, `ui-check`, `restart`) reading `LLAMA_SWAP_API_KEY` from systemd env in-process.
- [x] In `homelabbr`: add `wiki/.rgignore`, `scripts/lint-wiki.py`, fix malformed `||` rows in `homelab-services.md`, and deduplicate `wiki/AGENTS.md` + `wiki/CLAUDE.md` symlink (`17.1 KB -> 4.2 KB`).
- [x] Removed retired Glowdesk `192.168.0.141:/mnt/storage` NFS mount from KPC `/etc/fstab` so `df -h` no longer hangs.
