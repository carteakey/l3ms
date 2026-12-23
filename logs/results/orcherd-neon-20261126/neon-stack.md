> Preserved from the local Orcherd report area on 2026-12-21 as `neon-stack.md`. Historical point-in-time report; host paths and operational IDs are redacted. The reported commit was revalidated as an ancestor of `main`.

# Completion Report — `neon-stack` (`<OPERATIONAL_ID>`)

- **Branch:** `orcherd/neon-stack` (not pushed; awaiting `AUTHORIZED: push`)
- **Commit SHA:** `07db7f0b75d3461e758ef7a1bb79c790a21f30f6` (`07db7f0`)
- **Commit Message:** `chore(stack): clean llama-swap two-tier config, refresh README, and add host-tuning-check`

## Summary of Changes

1. **`llama-swap.yaml`** (`1,259 -> 449 lines`, validated with `llama-swap v265 -validate`: `22 model(s), 0 peer(s)`):
   - Removed ~400+ lines of commented-out retired models (`gpt-oss-*`, `qwen3-coder-next-*`, `mistral-small-4-*`, `nemotron-super-120b`, `qwen3-6-mtp-*`, `sarvam-30b`, `gemma-4-26b-qat-mtp-vision`, `nomic-embed-text-v1.5`, `qwen38-flash-next-plat-iq3s`) and unused retired macros (`ik_server`, `puzzle_server`, `sarvam_server`, `qwen38_exp_mtp_server`, `strata_iq3_config`, `strata_iq3s_config`, `strata_vision_iq4_config`, `strata_ple_q8_config`, `chat_template`).
   - Consolidated all duplicated alias blocks into native `aliases:` on their primary profiles (avoiding unnecessary unload/reload swaps on alias requests):
     - `qwen38-flash-next-plat`: `strata`, `plat`, `qwen38-flash-next-plat-ud-iq2`, `qwen38-flash-next-plat-ple-q8`, `plat-q8`
     - `qwen38-flash-next-plat-vision`: `strata-vision`, `plat-vision`, `qwen38-flash-next-plat-vision-iq4`, `plat-vision-iq4`
     - `qwen38-flash-next-plat-abliterated`: `abliterated`
     - `qwen38-flash-next-plat-abliterated-vision`: `abliterated-vision`
     - `qwen38-flash-next`: `qwen38-flash-next-ple-q8`, `gold-q8`
     - `humanizer-12b`: `humanizer`
     - `inkling-2-mini`: `inkling-2-mini-128k`
   - Repointed `qwen38-flash-next`, `qwen38-flash-next-exp`, `qwen38-flash-next-mtp`, and `qwen38-flash-next-vision` from the deleted `<HOME>/models/ISTA-DASLab/...` GGUF path to the live on-disk `<HOME>/models/unsloth/UD-IQ2_XS/Qwen3.8-Flash-Next-UD-IQ2_XS-00001-of-00003.gguf` (which includes the Q8_0 PLE shard 3), resolving all 6 `--local-paths` errors.
   - Kept `qwen3-8-27b-iq3-xxs` (pure-VRAM dense 27B @ 262k / 36.7 t/s) and kept `cpu_range: "0-11"` for P-core GPU-offloaded models.
   - Added macro `"ecores": "12-15"`, wrapped `embeddinggemma-2` with `taskset -c ${ecores}`, renamed `groups.embeddings` to `groups.co-resident` (`swap: false`, `exclusive: false`, members: `["embeddinggemma-2"]`), and organized all profiles under the 5 operational residency section headers (`Co-Resident CPU/E-Core Utilities`, `Primary Local Burst — Language & Vision`, `Fallback & Specialized Local LLMs`, `Media Engines`, `System One Decisions`).
   - Updated `comfyui_auto` description (`l2m2 adapter` -> `L3MS media runner`).
2. **`README.md`**:
   - Fixed the inaccurate "sub-10ms" decision latency claim -> explains 9B decision models (`vllm-d3-flash`, `cloudflare-clef-flash`) run ~65–110 ms on RTX 4070 (sub-10 ms requires ≤2B models).
   - Updated overview and primary language tiers to cover `qwen38-flash-next-plat` (`strata-lean`, 73.0 t/s), `inkling-2-mini` (`polystrata-4070`, 77.5 t/s fresh / 99.7 t/s edits), and pure-VRAM `qwen3-8-27b-iq3-xxs` (36.7 t/s @ 262k), linking `docs/stack-audit-and-redesign-2026-11-26.md` and `docs/inkling-2-mini-optimization.md`.
   - Clarified `L2M2_COMFY_URL` as a legacy env alias only, and replaced the stale `nomic-embed-text-v1.5` serving paragraph with `embeddinggemma-2` (CPU E-cores `12-15`, `co-resident` group).
3. **`AGENTS.md`** (`8,709 bytes`, `< 9 KB`):
   - Updated snapshot path rule to `.local/backups/llama-swap.yaml.bak-YYYYmmdd-HHMMSS`.
   - Removed stale `l2m2`/`l3ds` intro prose and hardcoded `32` profile count (retained factual sibling path `~/repos/l2m2-nsfw` / `L2M2_ROOT`).
4. **`maintenance/check-serving-configs.py` & `maintenance/test_serving_guardrails.py`**:
   - Added `aliases:` and `groups:` parsing (`parse_llama_swap_full`, keeping `parse_llama_swap` backwards-compatible) and invariants: unique aliases, no alias/model-ID collisions, valid canonical model IDs in `groups:`, and non-exclusive group members must not bind shared `${inference_port}`.
   - Added unit tests covering valid and invalid `aliases:` and `co-resident` group cases (`6/6` passing).
5. **`maintenance/host-tuning-check.sh`** (executable `0755`):
   - Non-destructive read-only host audit covering DDR5 DIMM speed (`inxi -m` / `dmidecode` fallback) & zram swap, CPU governor/EPP/turbo & Alder Lake P/E topology (`0-11` / `12-15`), `vm.swappiness` (warns > 20), THP with explicit Strata 2 MiB hugepage caveat, `ananicy-cpp` & `scx` (`sched_ext`) state, NVIDIA driver & VRAM, and local disk usage (`df -hlT` only).
   - Supports `--print-remediation` to print exact copy-pasteable commands without mutating the host.

## `git diff --stat`

```text
 AGENTS.md                              |    6 +-
 README.md                              |   55 +-
 llama-swap.yaml                        | 1142 ++++++--------------------------
 maintenance/check-serving-configs.py   |  133 +++-
 maintenance/host-tuning-check.sh       |  254 +++++++
 maintenance/test_serving_guardrails.py |   67 ++
 6 files changed, 690 insertions(+), 967 deletions(-)
```

## Verification Results

| Command | Result |
| --- | --- |
| `python3 maintenance/check-serving-configs.py --local-paths` | **PASS** (`Serving config check passed (with local path verification).`) |
| `python3 -m unittest -v maintenance/test_serving_guardrails.py` | **PASS** (`Ran 6 tests in 0.003s — OK`) |
| `bash -n maintenance/host-tuning-check.sh` | **PASS** (exit 0) |
| `./maintenance/host-tuning-check.sh` & `--print-remediation` | **PASS** (exit 0; reported 4 live host warnings read-only: DDR5-4800, `vm.swappiness=150`, `ananicy-cpp` active, `<DEV_ROOT>` 100% / 1.4G free) |
| `L3MS_ROOT=<L3MS_ROOT> LLAMA_SWAP_API_KEY=dummy ~/bin/llama-swap -config llama-swap.yaml -validate` | **PASS** (`config is valid: 22 model(s), 0 peer(s)`) |
| `python3 docs/generate_dashboard_data.py --help` + `parse_models()` check | **PASS** (`parse_models()` parses all 22 models cleanly without choking on `aliases:`) |
| `wc -c AGENTS.md` | **PASS** (`8709` bytes, `< 9 KB`) |

## Not Run & Caveats

- **Not run:** Live `llama-swap.service` restart / HTTP smoke tests and host sysctl mutations were deliberately not run per task constraints (worktree-only, no live service or host mutation).
- **Dashboard metadata test caveat:** `python3 -m unittest docs/test_generate_dashboard_data.py` passes 11/12 checks (including `test_published_commands_do_not_include_host_paths_or_router_macros` against our refactored `llama-swap.yaml`); the 1 expected failure is the pre-existing stale `docs/dashboard-meta.json` missing `inkling-2-mini`, `inkling-2-mini-llama`, `inkling-2-mini-unbound-v2.1`, and `nemotron-3.5-bolt` (owned by the site workstream, untouched here).
- **Fallback Qwen3.8 weight repointing:** `qwen38-flash-next`, `qwen38-flash-next-exp`, `qwen38-flash-next-mtp`, and `qwen38-flash-next-vision` were repointed from deleted `ISTA-DASLab` IQ3_XXS files to the on-disk Unsloth `UD-IQ2_XS` shards so `--local-paths` passes; recommend a quick wake/smoke check on those fallback profiles after reloading `llama-swap.service`.
