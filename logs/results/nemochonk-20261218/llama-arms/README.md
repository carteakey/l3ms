# NemoChonk llama.cpp arms, including the MTP head

Ready-to-run arm list for `llama-server` on the RTX 4070 (12 GB) + i5-12600K, one switch off the
wave-1 cache config `--cpu-moe --moe-cache-mib 5632 -t 6 -tb 10 -b 128 -ub 128`
(`logs/results/nemochonk-20261218/README.md`). Nothing here has been run yet: no model was loaded and no
GPU was queried to build it.

```bash
bash logs/results/nemochonk-20261218/llama-arms/run.sh --dry-run    # print the exact commands
bash logs/results/nemochonk-20261218/llama-arms/run.sh              # all 10 arms, in order
bash logs/results/nemochonk-20261218/llama-arms/run.sh base mtp3    # a subset
python3 logs/results/nemochonk-20261218/llama-arms/llama_arm.py --dry-run mtp3
```

`run.sh` keeps the wave-1 guards (`require_heavy_slot`, `require_router_down`, `cpu-power-state.sh`
before and after every arm, frontmatter capture, router restore plus `l3ms-ctl.sh health`). Each arm runs
`llama_arm.py ARM OUTDIR`, which is `../probe.py`'s correctness phase plus `../sweep/steady.py`'s
steady-state phase:

- correctness phase: byte-identical to wave 1, because the base command and the seven questions are
  imported from `probe.py` rather than copied (`llama_arm.py` only appends the arm's `args`).
- steady phase: warm-ups discarded, then at least 8 greedy 384-token generations on **one fixed prompt**
  (`STEADY_PROMPT_INDEX`, default 0), so a spread is noise rather than prompt variance; prompts imported
  from `sweep/steady.py` so the numbers stay comparable with the Strata sweep. `steady.py` refuses
  non-Strata configs, which is why the llama path lives here instead of there.
- per steady row: `tg_tps`, `pp_tps`, `predicted_n`, `finish`, `read_bytes`, and for the MTP arms
  `draft_n` / `draft_n_accepted` (llama-server reports both in `timings`, `tools/server/server-common.cpp:165-166`).
- per arm: `<arm>.json` with `startup_s`, `min_available_mib`, `peak_card_mib`, `peak_util_pct`,
  `load_read_bytes`, `steady_n`, `tg_steady_mean/min/max/spread_pct`, `draft_accept_pct`, `short_probes`.
  Rows go to `ledger.jsonl` in the same shape `../summarize.py` already reads.

## Does `draft-mtp` support `arch = nemochonk`? Yes, verified in `e5d71b589`

| evidence | reading |
|---|---|
| `src/models/nemochonk.cpp:194-205` | the arch builds a `LLM_GRAPH_TYPE_DECODER_MTP` draft graph when `params.gtype` is MTP, and a trunk graph otherwise (`build_mtp` at `:260-284`: `nextn.eh_proj` over `concat(enorm(h), hnorm(e))`, `shared_head_norm`) |
| `src/models/nemochonk.cpp:56-58` | `n_layer_nextn > 1` throws, so exactly one MTP layer is supported - that is what the shipped head is |
| `src/models/nemochonk.cpp:91-93` | a trunk file that carries MTP tensors must be loaded with the head as a draft (`if (nf.trunk && !ml.load_mtp) throw "load the NemoChonk MTP head as a draft model"`) |
| `src/llama-model.cpp:4350-4365` | `nextn_flags()` treats a file without `blk.0.attn_norm` as MTP-only and skips the trunk layers - so a separate head file is the supported shape |
| `common/common.cpp:2189` | `--spec-type draft-mtp` sets `mparams.load_mtp`, the switch that line 91-93 requires |
| `common/speculative.cpp:77`, `:2028`, `:3411` | `"draft-mtp"` is a registered type and its config is only enabled with a draft context (`-md`), which matches the reported usage |
| `common/arg.cpp:589-594` | when `--spec-type` is omitted, the type is inferred from the draft GGUF's metadata (first split only) - we pass it explicitly anyway |

Flags, from `llama-server --help` (no model load): `--spec-draft-model/-md/--model-draft FNAME`,
`--spec-type` (accepts `draft-mtp`), `--spec-draft-n-max N` (default 3), `--spec-draft-ngl/-ngld N|auto|all`,
`--spec-draft-n-cpu-moe/-ncmoed N`, `--spec-draft-p-min P`, `--spec-draft-threads/-td N`.
`--fit off` (what `probe.py` sets) means placement is explicit: `-ngl` for the trunk, `-ngld` for the head.

The downloaded head is the right shape:

```
mtp-NemoChonk-Nano-95B-A7B-Preview-Q8_0.gguf   3,530,492,736 B (3.29 GiB)
  general.architecture = nemochonk, block_count = 41, nextn_predict_layers = 1, n_expert = 512
  29 tensors: blk.40.{attn_*,ffn_*,nextn.*}  +  token_embd.weight + output.weight
  no blk.0..39 tensors -> MTP-only export, exactly what nextn_flags() expects
Trunk shards: block_count = 40, no nextn tensors at all
  -> the trunk loads standalone (wave 1) and the head is a separate draft, as the code requires
```

## VRAM budget, measured from the GGUF tensor tables (not estimated)

Byte totals computed from both trunk shards and the head, using the per-type block sizes
(F32 4 B, F16/BF16 2 B, Q8_0 34 B/32, Q8_1 36 B/32, MXFP4 17 B/32):

| component | size | where it goes |
|---|---|---|
| trunk non-expert (`attn_*`, `ffn_*_shexp`, `ffn_*_inp`, `ffn_latent_*`, norms, `token_embd`, `output`) | **5.36 GiB** | GPU (`-ngl 99`) |
| trunk experts (`*_exps`, 56 tensors, MXFP4) | **44.62 GiB** | CPU / mmap (`--cpu-moe`); matches the 44.62 GiB the Strata engine logs, which cross-checks the arithmetic |
| MTP head total | 3.37 GiB | draft: 1.77 GiB dense (**incl. its own 1.69 GiB `token_embd`+`output`**) + 1.59 GiB in 2 MXFP4 expert tensors |
| free VRAM at the wave-1 baseline | 11,384 MiB | `env.md` `vram_free_baseline_mib` |
| wave-1 measured ceiling | 11,729 MiB | `peak_card_mib` of the `cache` arm (desktop included) |

So an MTP arm costs 5.36 + 3.37 = **8.73 GiB** of weights on the card before KV/scratch/buffers, which is
why every MTP arm drops `--moe-cache-mib` from 5,632 to 2,048: 5.36 GiB (5,488 MiB) + 3.37 GiB (3,449 MiB)
+ ~1.2 GiB KV/scratch/buffers + 2,048 MiB cache = 11.2 GiB, i.e. at the wave-1 ceiling.
`mtp3_draftcpu` buys back 1.59 GiB by putting the head's two expert tensors on the CPU (`-ncmoed 1`) and
spending it on a 3,584 MiB cache - it may still lose, because every drafted token then reads 1.59 GiB over
PCIe, so it is in the list as the placement A/B.

## Arms

| arm | one switch off the base | why |
|---|---|---|
| `base` | - (control) | the README config re-measured in the same window as everything else |
| `mtp1` | `-md @MTP@ --spec-type draft-mtp --spec-draft-n-max 1 -ngld 99 --moe-cache-mib 2048` | 1 drafted token per step: the cheapest accept-rate probe |
| `mtp2` | same, n-max 2 | |
| `mtp3` | same, n-max 3 | llama.cpp's default depth |
| `mtp3_draftcpu` | n-max 3, `-ncmoed 1`, `--moe-cache-mib 3584` | head experts on CPU in exchange for a bigger trunk cache |
| `cache_max` | `--moe-cache-mib 6656` | largest cache that can fit (+1,024 MiB over the base) |
| `threads8` | `-t 8 -tb 8` | wave 1 fixed 6/10; this is the untested mid point |
| `threads10` | `-t 10 -tb 10` | batch and decode on all P-cores |
| `shexp_gpu` | `-ot '\.ffn_(gate\|up\|down)_shexp\.weight=CUDA0' -ot 'token_embd\.weight=CUDA0'` | `--cpu-moe` only moves `*_exps`, so this proves the shared expert and embedding are card-resident (a no-op if they already are) |
| `pcore` | `-Cr 0-11 -Crb 0-11 --poll 50` | pin to the 6 P-cores (0-11 with HT); 12-15 are E-cores |

`args` are appended after the base command (`-t 6 -tb 10` etc.), and llama.cpp keeps the last value, so an
arm's `-t 8` wins. `@MTP@` expands to `$NEMO_MTP` or
`/mnt/media/models/mtp-NemoChonk-Nano-95B-A7B-Preview-Q8_0.gguf`.

## What to look at when the rows land

1. `tg_steady_mean` per arm against `base` (steady probes only; warm-ups are discarded). Wave 1's band on
   20-45-token prompts was wide enough to hide a 10% delta, which is why the steady phase exists.
2. `draft_accept_pct` for the MTP arms. If n=3 accepts under ~40% the extra draft work usually loses on a
   12 GB card, and `mtp1` or `mtp2` should win instead.
3. `min_available_mib` (must stay >= 12,000) and `peak_card_mib` (must stay under ~11,700) per arm.
4. `short_probes`: a steady probe that hit EOS early is flagged, not silently averaged.

## Harness validity (answering the nemo-review audit, msg-adc6520e29c5)

| audit item | status in this directory |
|---|---|
| 1. `nc_http_server.hpp:1208` reports `pred_n = gen_cnt - 1`, rates ~0.26% low | every row carries `completion_tokens` from `usage` plus `tg_tps` recomputed as `completion_tokens * 1000 / predicted_ms`; the engine's own field is kept as `tg_tps_reported` with `tg_tps_delta_pct`. The `usage`/`timings` count mismatch is a **warning**, not a rejection, because every Strata 384-token row has it; `STRICT_TOKENS=1` opts into rejecting it. (The shared `summarize.py` is another seat's file and still uses the engine field for Strata rows.) |
| 2. `steady.py` had no finish/token validity filter | the filter is real here: a probe is measured only if `finish_reason == "length"`, `completion_tokens == TG_TOKENS`, and `exact_tps()` produced a number. Failures go to `invalid_probes` with their reasons and never enter a statistic; count mismatches go to `warn_probes`. |
| 3. spread over different prompts, fixed order, page-cache carry-over | one fixed prompt by default (`PROMPTS=all` keeps `per_prompt` stats instead of pooling), **median + MAD**, and `run.sh` interleaves the control: `--brackets N` (default 2) runs `base arm base arm ... base`. Warm-up is interval based: it continues until `WARM_STABLE_INTERVALS` (2) consecutive **per-interval** reads are below `WARM_STABLE_MIB` (64 MiB) *and* the decode rate moved less than `WARM_RATE_TOL_PCT` (5%) between probes, max 6. Intervals are recorded in `warmup_intervals_mib`. |
| 4. prefill arms, `--repeats 1`, `build-v3`/ctx4096, no GPU-mode receipt | **not this directory.** Those are `nbench.sh`/`kbench`'s; this harness is decode-only, one binary, one ctx, and never claims the 8.5x. |
| 5. missing raw logs/manifest, untracked harness | `run.sh` writes `manifest.json` (order, git HEAD, dirty flag, sha256 of `llama_arm.py`, `run.sh`, `probe.py`, `steady.py` and the `llama-server` binary) next to every arm's log, ledger and JSON. `bench-models/nemochonk-kld.sh` now writes the same provenance as `harness.txt` in its run directory. |

Env knobs: `TG_PROBES` (min 8), `TG_WARMUP`/`TG_WARMUP_MAX`, `WARM_STABLE_MIB`,
`WARM_STABLE_INTERVALS`, `WARM_RATE_TOL_PCT`, `STRICT_TOKENS=1`, `STEADY_PROMPT_INDEX`,
`PROMPTS=fixed|all`, `BRACKETS`.

Two honest limitations: llama.cpp exposes **no** MoE-cache hit counter (grep for a cache-hit log line in
`src/` and `tools/server/` returns nothing), so decode-rate stability is the warm-up proxy here rather than
hit rate; and this directory's numbers are a decode harness, not a prefill measurement (`nbench.sh` owns
those).

## Risks

- `cache_max` may fail to start (11.7+ GiB of card already measured at 5,632 MiB cache). A startup failure
  is recorded by `llama_arm.py` as an exception plus the log, which is a result, not a crash of the runner.
- The MTP head's 1.69 GiB `token_embd`+`output` is wasted VRAM in principle (an MTP head could share the
  trunk's), but the file ships its own copies and there is no flag to skip them; the only lever is
  `-ncmoed`.
- `shexp_gpu` is the arm least likely to move anything: it exists to make the placement explicit rather
  than assumed. If it matches `base` within noise, the shared expert was already on the card.
- `--load-mode mmap` is what keeps 44.62 GiB of experts file-backed. Do not switch to `--load-mode none`
  to please the "tensor overrides + mmap" warning, and do not add `--mlock`.
- The MTP arms change what "greedy" means only in so far as drafting is speculative; the emitted tokens
  are the trunk's, so `exact` in the correctness phase must still be 7/7. An MTP arm that loses a
  correctness answer is a bug, not a speed result.
