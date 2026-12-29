---
name: strata-tokens
description: Audit, monitor, and report token throughput and cumulative token accounting for Strata under L3MS across live sessions, current active deployments, and host history. Use when checking total tokens processed, inspecting prompt/generation ratios, or analyzing KV cache reuse.
tags: [gpu]
---

# Strata Token Accounting

This skill provides utilities and procedures for inspecting cumulative token throughput, live session metrics, prefix/KV-cache reuse, and historical processing statistics for **Strata** (Platinum tier) running under the **L3MS** model server.

## Overview & Architecture

Under L3MS, the Strata family spans both `carteakey/adastrata` builds (`vendor/polystrata-lean` for Qwen3.8 / Inkling, `vendor/adastrata-integration` on `develop`) and external / archived Strata deployments (`vendor/strata-q4-next` for Qwen4, `vendor/strata-ncx-0244` and `vendor/strata-ncx-patched` for NemoChonk `ncx`, `vendor/strata-glimmer` for Glimmer). Each engine keeps its own control package, tokenizer path, and log file — resolve them from the active serving JSON in `llama-swap.yaml` rather than assuming `vendor/strata-lean`.

Token telemetry is available at three layers:

1. **Live Runtime Metrics**: The active Strata/PolyStrata Python control (`server.py` / `strata_control` on `:8089` under `llama-swap`, or `--port` in private runs) exposes live session counters via `GET http://127.0.0.1:<PORT>/metrics`.
2. **Active Deployment Logs**: Engine logs across the live deployments (`vendor/polystrata-lean/*.log`, `vendor/strata-q4-next/*.log`, `vendor/strata-ncx-0244/*.log`, `vendor/strata-ncx-patched/*.log`, `vendor/strata-glimmer/*.log`) record exact per-request prompt prefill, reuse, and decode tokens.
3. **Historical Host Logs**: Archived engine logs across `vendor/*/*.log` (including archived `vendor/strata-lean`) provide all-time host accounting with inode deduplication.

### Token Classification

Every logged request records:
- **Prompt Tokens**: The total context size of the prompt.
- **Reused Tokens**: Tokens matched in the persistent conversation cache / KV cache prefix (0 ms compute cost).
- **Read Tokens**: Net new tokens ingested during prefill phase (`Prompt Tokens - Reused Tokens`).
- **Generated Tokens**: Completion tokens produced during the speculative autoregressive decode phase.

Engine log format:
```
strata serve: prompt <PROMPT> tokens = <REUSED> reused + <READ> read in <PREFILL_MS> ms, <GENERATED> generated in <DECODE_MS> ms ...
```

---

## Workflow

### 1. Run Complete Token Accounting Audit

Execute the bundled token counter script:

```bash
python3 .agents/skills/strata-tokens/scripts/count_tokens.py
```

For programmatic pipelines and JSON output:
```bash
python3 .agents/skills/strata-tokens/scripts/count_tokens.py --json
```

The script automatically:
- Detects the active Strata/PolyStrata/ncx control port from running processes (falling back to `8089` then `10022`) and identifies the active control script / config JSON when visible on the command line.
- Pulls live completed requests, prompt reuse, and in-flight request status from `/metrics`.
- Scans and sums active deployment logs across `vendor/polystrata-lean`, `vendor/strata-q4-next`, `vendor/strata-ncx-0244`, `vendor/strata-ncx-patched`, and `vendor/strata-glimmer`.
- Aggregates all non-benchmark historical host logs in `vendor/*/*.log` with inode deduplication to eliminate hardlinked worktrees.

### Resolve Tokenizer and Control per Engine

Before counting tokens offline or reproducing prompts against an engine, read `exe`, `cwd`, `tokenizer` / `--tokenizer`, and `log` directly from its serving JSON (`llama-swap.yaml` -> `--config <path>`):

| Tier | Engine binary | Paired control & tokenizer |
| :--- | :--- | :--- |
| `qwen4-35b-a3b` | `vendor/strata-q4-next` (`0.1.97` package) | `strata-q4-next` control `0.1.97`, pack tokenizer in JSON |
| `qwen38-flash-next-plat` | `vendor/polystrata-lean/build/strata` | `polystrata-lean/terminal/serve/server.py` (poly.12) |
| `inkling-2-mini` | `vendor/polystrata-lean/build/strata-poly` | `polystrata-lean/terminal/serve/server.py`, `poly-pack/tokenizer` |
| `nemochonk-95b-a7b-iq3s-vision` | `vendor/strata-ncx-0244` (`ncx 0.1.96`) | Paired `ncx-0244` control + vision tokenizer (`dc2dbe2d1` `[IMG]` template) |
| `muse-glimmer-1.5-30b` | `vendor/strata-glimmer` (`0.1.90` package) | External `strata-glimmer` control + model tokenizer |

---

### 2. Live Runtime Inspection (Ad-hoc)

To inspect only the currently running engine instance directly:

```bash
# Total session counters (fixed inference port is 8089 under llama-swap)
curl -s http://127.0.0.1:8089/metrics | jq '.totals'

# In-flight generation progress (phase, prompt, generated count, decode rate)
curl -s http://127.0.0.1:8089/metrics | jq '.live'

# Recent completed requests with timing breakdown
curl -s http://127.0.0.1:8089/metrics | jq '.requests[0:3]'
```

---

### 3. Monitoring via `llama-swap` Journal

When inspecting active requests streaming through the `llama-swap` user service:

```bash
# Monitor live generation logs
journalctl --user -u llama-swap.service -f | grep -E "\[strata\] (reading the prompt|thinking|writing|done)"

# Count requests completed during the current llama-swap daemon lifetime
journalctl --user -u llama-swap.service --no-pager | grep -c "\[strata\] done:"
```

---

## Log Locations Reference

- Active deployments:
  - `vendor/polystrata-lean/*.log` (Qwen3.8-Flash-Next `strata` and Inkling 2 Mini `strata-poly`)
  - `vendor/strata-q4-next/*.log` (Qwen4-35B-A3B `0.1.97` external package)
  - `vendor/strata-ncx-0244/*.log` and `vendor/strata-ncx-patched/*.log` (NemoChonk IQ3_S vision and text fallback)
  - `vendor/strata-glimmer/*.log` (Muse Glimmer 1.5 30B external package)
- Archived historical reference: `vendor/strata-lean/*.log` (`v0.1.45`, read-only history)
- Configuration files:
  - `llama-swap.yaml` (authoritative serving source of truth)
  - Tracked JSON mirrors in [`maintenance/configs/strata/`](../../../maintenance/configs/strata/)
