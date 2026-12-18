# NemoChonk server knobs (Part A)

Source: `vendor/strata-nemochonk-cand/engine/src/nemochonk/nc_main.cpp` (`print_usage` + the
`--flag` chain at 560-622) and every `getenv()` under `engine/src/nemochonk/` and the headers it
includes. "run.sh" = what `logs/results/nemochonk-20261218/{run.sh,probe.py}` passes today:
`--model <shard1> --ctx 2048 --chunk 128 --vram-reserve-gb 0.75 --cpu-threads 6 --reasoning low`
plus `configs/strata.json`'s `--promote 3`, then `--host 127.0.0.1 --port <ephemeral>`.

Decode-t/s column: **yes** = moves expert slots, expert bytes, or tokens/step; **no** = correctness,
loading or output-shape only; **pp only** = prefill/setup.

| Flag / env | Default | run.sh passes | Affects decode? | Why |
| --- | --- | --- | --- | --- |
| `--model` | — | shard 1 `.gguf` | no | input |
| `--ctx` | 8192 | 2048 | yes (indirect) | KV rows trade VRAM against expert slots |
| `--chunk` | 0 (auto 256..4096) | 128 | pp only | prefill chunking; `nc_main.cpp:582` |
| `--vram-experts-gb` | -1 (auto fill) | — | **yes** | caps VRAM expert cache per GPU; `:583` |
| `--vram-reserve-gb` | 0.375 | **0.75** | **yes** | headroom kept from the expert cache; `:584` |
| `--promote` | 3 | 3 (explicit) | **yes** | LRU promotion threshold in decode; `:601`, ring allocs `nc_engine.cu:3755` |
| `--expert-profile` | auto | — (auto) | **yes** | hot-expert preload order; `:602`, resolve `nc_engine.cu:674` |
| `--lookup` | 0 (off) | — | **yes** | n-gram/suffix speculation, `:617`; `SuffixDrafter` built at `nc_engine.cu:4081-4083`, used `4663-4700`, synced `nc_engine.cu:913` |
| `--lookup-max-t` | 5 | — | **yes** | drafts per step, clamped 1..5; `:618`, `nc_engine.cu:4700` |
| `--kv` | bf16 | — (bf16) | **yes** (indirect) | `bf16|q8_0|q4_0`; frees VRAM for experts; `:590` |
| `--elastic` / `--kv-init` | 0 / 4096 | — | maybe | VMM KV<->expert borrowing; `:585-589` |
| `--overlap` | 1 | — | maybe | shortcut MoE CPU/GPU overlap; `:603` |
| `--cpu-threads` | auto | 6 | **yes** | AVX2 cold-expert threads; `:604` |
| `--mtp` / `--mtp-dir` / `--mtp-depth` / `--mtp-adaptive` / `--mtp-sample` | 0 / — / 3 / 1 / 1 | — | **yes** if a head exists | `:610-614`; NemoChonk MTP weights are not on this box |
| `--gpus` / `--gpu-ids` / `--split` / `--peer-device` / `--peer-direct` / `--peer-auto` | 1 / — / auto / — / — / 0 | — | no here | multi-GPU only; `:575-580` |
| `--kv-init` | 4096 | — | maybe | only with `--elastic 1` |
| `--gen`, `--pp`, `--tg`, `--repeats`, `--bench`, `--serve`, `--port`, `--host`, `--served-model-name` | 128, 512/2048, 128, 1, off, off, —, 127.0.0.1, basename | `--host/--port` | no | harness shape |
| `--mtp-*` env `STRATA_PEER_DIRECT_SIGNAL` | unset | — | no here | single GPU; `nc_main.cpp:643`, `nc_engine.cu:3215` |
| `STRATA_PCIE_COLD_PREFILL` | unset = auto probe | unset (**auto ran, measured 6.6 GB/s, staging off**) | **yes** | `-1` auto / `0` off / `1` force; `nc_engine.cu:3762-3780`, probe at `3776-3802` |
| `NC_SPILL_DIR` | unset | `$HOME` (run.sh) | yes (indirect) | file-backed GGUF experts past 10 GiB heap; `nc_engine.cu:616-633` |
| `STRATA_TEST_MMPROJ` | unset | — | no | `nc_unit_test.cpp:1836` only |
| `--mmproj` / `--image` | unset | — | no | vision path, not used text-only |
| `--dump-taps` | unset | — | no | parity dumps |
| `--temp/--top-p/--min-p/--top-k/--seed` | 0.0 / 1.0 / 0.005 / 0 / 42 | — | no | sampled probing only; probe.py sends `temperature: 0` |

Everything else in `engine/src/` that reads the environment is under `tests/`, `bench/` and
non-nemochonk engines, so the knob surface for this server is the table above. Ten of those knobs
plausibly move decode t/s, which is why `arms.txt` keeps one switch per arm and stays at eight.

## What the sweep records beyond decode

Decode metric: `tg_steady_mean` = mean of `TG_PROBES` (4) greedy probes of `>= TG_TOKENS` (384)
tokens after `TG_WARMUP` (2) discarded ones, reported with its spread and flagged "not comparable"
above 3%. The six scored prompts stay as the correctness gate (they generate 20-45 tokens each, so
their median is warm-up dominated). The server has no `ignore_eos` (`nc_http_server.hpp:848-867`),
so the steady prompts are fixed long-output texts and any probe that stops early is reported with
its `predicted_n` instead of being dropped.


`probe.py` already writes `startup_s`, `peak_card_mib`, `min_available_mib`, `load_read_bytes` and
per-request `read_bytes` into `<arm>.json`, and stores the full `/v1` `timings` object (which
includes `vram_hit_pct` and `mtp_accept_pct`, `nc_http_server.hpp:1210-1227`) in `ledger.jsonl`.
`sweep/summarize_sweep.py` adds the two log lines that are not in JSON:

- `[nc]   GPU 0 PCIe H2D probe: X.X GB/s (CPU=N thr) -> cold-expert GPU prefill ...`
  (`nc_engine.cu:3802`) — the 20 GB/s gate from AGENTS.md is applied per row.
- `[nc] file-backed GGUF experts: N MiB` (`nc_engine.cu:631`) — proves spill, not zram.

**Gap:** `lru_promotions` is printed only on the bench path (`nc_main.cpp:955`), not by the HTTP
server, so server-mode rows show `-`. To get it, run the same arm once with
`--bench --pp 512 --tg 128` instead of `--port`, or read `stats().lru_promotions` from a patch.
