# Maintenance & Operational Scripts (`maintenance/`)

Supported operational helpers, serving config guardrails, runtime/workflow installers, and offline regression suites for `L3MS`. All `.sh`, `.py`, and `.c` scripts across `bench-models/` (top level, `experimental/`, `archive/`) and `maintenance/` (top level, maintained subdirs `colab/`, `eval/`, `finetune/`, plus `experimental/` and `archive/`) are indexed in [`scripts-manifest.json`](scripts-manifest.json) and checked by [`check-serving-configs.py`](check-serving-configs.py).

| Tier | Location | Policy |
| :--- | :--- | :--- |
| **Supported** | `maintenance/` (top level) & maintained subdirs (`colab/`, `eval/`, `finetune/`) | Top-level `maintenance/*.sh` scripts appear in the TUI Maintenance tab. Enforced by `bash -n`, `shellcheck -S error` (`maintenance/*.sh`, `maintenance/colab/*.sh`), Python unit tests, and `check-serving-configs.py`. (`configs/`, `codemode/`, `sudoers/`, `systemd/`, and `tuned/` hold non-shell config/JS helpers.) |
| **Experimental** | [`experimental/`](experimental/) | Legacy/ad-hoc engine builders, one-off experiment runners, and non-serving quant downloaders preserved for provenance. Excluded from TUI top-level list and strict router/ShellCheck gates; syntax-checked (`bash -n`). |
| **Archive** | [`archive/`](archive/) | Scripts for retired models or retired systemd services. Excluded from TUI list and strict ShellCheck gates; syntax-checked (`bash -n`). |

## Supported Highlights

- **Guardrails & Schemas:** `check-serving-configs.py`, `gen-serve-schema.py`, `check-serve-bench-drift.sh`, `experiment-report.py`, `worktree-sweep.py`, `scripts-manifest.json`
- **Service & Host Operations:** `l3ms-ctl.sh` (including `maintenance status|on|off` with dry-run, confirmation, KillMode/GPU/port preflights, health verification, and a gitignored audit log; see [`docs/llama-swap-runbook.md](../docs/llama-swap-runbook.md#maintenance-mode-and-client-pause-behavior)`), `cpu-power-state.sh`, `l3ms-cpu-power-helper.sh`, `set-cpufreq-performance.sh`, `host-tuning-check.sh`, `run-l3ms-kpc.sh`, `install-llama-swap.sh`, `refresh-llama.sh`
- **Active Downloaders & Decision Tools:** `download-ud-iq2_xs.py`, `gguf-decision-check.py`, `gguf_tensor_types.py`, `prepare-nagi-smol-env.sh`, `fetch-nagi-smol.py`
- **Media Runtimes, Workflows & Verification:** `setup-media-runtimes.sh`, `refresh-audio-cpp.sh`, `install-nemotron-transcribe.sh`, `download-nemotron-ranges.py`, `comfy-cli.sh`, `comfyui-service.sh`, `run-comfyui.sh`, `run-comfy-mcp.sh`, `check-comfy-mcp.py`, `register-comfy-mcp.sh`, `setup-comfyui.sh`, `setup-*-comfyui.sh`, `setup-ltx-2.5.sh`, `setup-minimax-h3-*.sh`, `download-media-stack.sh`, `export-qwen-image-workflows.py`, `archive-media-models.sh`, `restore-media-model.sh`, `grade-images-with-vision-tier.py`, `probe-breeze-*.py`, `test-audiocpp-via-llama-swap.sh`, `test-humanizer.py`
- **CI Unit Test Suites:** `test_serving_guardrails.py`, `test_experiment_report.py`, `test_worktree_sweep.py`, `test_l3ms_ctl.py` (mocked maintenance lifecycle; no live systemd/router/GPU access), `test_media_maintenance.py`, `test_comfy_ltx_yue2_workflows.py`, `test_fetch_nagi_smol.py`, `test_nagi_env_relocation.py`

See [`experimental/README.md`](experimental/README.md) and [`archive/README.md`](archive/README.md) for non-supported scripts.
