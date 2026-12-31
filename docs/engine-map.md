# Engine map: which binary actually serves which tier

Verified on 2026-12-16 against the running configuration, not from memory. Every version below
came from `--version` on the binary the config names, and every binary came from
`exe` in the config that `llama-swap.yaml` points at.

Re-verify with:

```bash
# what each tier launches
python3 - <<'PY'
import yaml,re
d=yaml.safe_load(open('llama-swap.yaml'))
for n,m in d['models'].items():
    print(f"{n:44s}", ', '.join(dict.fromkeys(re.findall(r'\$\{(\w+)\}', m.get('cmd') or ''))))
PY

# what each config's binary reports
python3 -c "import json;print(json.load(open('vendor/polystrata-lean/strata-ud-iq2_xs-ple_q8.json'))['exe'])"
vendor/polystrata-lean/build/strata --version
```

## Served tiers

| tier | engine binary | engine | control | config |
| :--- | :--- | :--- | :--- | :--- |
| `qwen4-35b-a3b` | `strata-q4-next/components/shapes/q4_lite/engine/0.1.97-linux-x86_64-cuda-cuda13/strata` | **0.1.97** | 0.1.97 | `strata-q4-next/strata-qwen4-35b-a3b-iq3xxs-df2-k8v4-vision.json` |
| `nemochonk-95b-a7b-iq3s` (added 2026-12-24) | `strata-ncx-topk/build-ada/ncx` (through the link `strata-nemochonk`) | **v0.2.42** `ncx`, patched | same tree, Python from 0.1.90 | `strata-ncx-patched/strata-nemochonk-iq3s.json` |
| `nemochonk-95b-a7b-iq3s-vision` (added 2026-12-24) | `adastrata-releases/<sha256>/strata-nemochonk` (promoted 2026-12-30; rollback `9bc0f091...` or `strata-ncx-0244/build-ada/strata-nemochonk`) | **v0.2.44** `ncx` (`adastrata` `develop` `90a1ee765`: `v0.2.47` `#12228` + P18/P19/P16 `NCX_IQ_PP_INT8` + `d65c59f33` image `STOP` + `7bde81d64` `--conversation-cache-ckpts 3`) | paired `strata-ncx-0244` Python control (`dc2dbe2d1`) | `strata-ncx-0244/strata-nemochonk-iq3s-vision.json` |
| `qwen38-flash-next-plat` | `polystrata-lean/build/strata` | **0.1.66** | poly.12 | `polystrata-lean/strata-ud-iq2_xs-ple_q8.json` |
| `qwen38-flash-next-plat-vision` | `polystrata-lean/build/strata` | **0.1.66** | poly.12 | `polystrata-lean/strata-vision-ple_q8.json` |
| `inkling-2-mini` | `adastrata-releases/<sha256>/strata-poly` (promoted 2026-12-29; rollback `polystrata-lean/build/strata-poly`) | **0.1.66** (poly engine + `bff707d4d` cold PCIe retry) | poly.12 | `polystrata-lean/polystrata-inkling2-iq3s-256k.json` |
| `gemma-4-26b-qat`, `gemma-4-26b-qat-mtp` | `llama.cpp/build/bin/llama-server` | build 13300 | - | `vendor/llama.cpp` → `llama.cpp-master` |
| `humanizer-12b`, `vllm-d3-*`, `cloudflare-clef-flash` | `llama.cpp-master/build/bin/llama-server` | build 13300 | - | llama.cpp |
| `embeddinggemma-2` | `llama.cpp-master/build/bin/llama-server` (E-cores) | build 13300 | - | llama.cpp |
| `liquid-d1-2b` | `llama.cpp/build/bin/llama-server` | build 13300 | - | llama.cpp |
| `kokoro-82m` | `audio.cpp-v0.9.6/build/bin/audiocpp_server` | v0.9.6 | - | audio.cpp |
| `ace-step-1.5` | `acestep.cpp/build/ace-server` | ace-step-1.5 | - | acestep.cpp |
| `nemotron-3.5-transcribe`, `cohere-transcribe-2.0` | `/mnt/media/models/asr/nemotron/runtime/speech` | speech.cpp | - | speech.cpp |
| `comfyui_auto` | ComfyUI | v0.46.3 | - | ComfyUI |

## Lineage: which upstream each engine follows

| our engine | upstream | our version | upstream newest (2026-12-16) | gap |
| :--- | :--- | :--- | :--- | :--- |
| `qwen4-35b-a3b` | `Niko1221/Strata` | **0.1.97** (`v0.2.45`) | `v0.2.45` | **current** |
| `qwen38-flash-next-plat` family | `simplexai-labs/PolyStrata` (our lean cut) | **0.1.66** = poly.12, core Strata `0.2.20` | Strata `v0.2.32` engine `0.1.81`; PolyStrata `poly.16-rc.2` (core still `0.2.20`) | **11 engine releases behind** |
| `inkling-2-mini` | `simplexai-labs/PolyStrata` (our lean cut) | `strata-poly` poly.12 | PolyStrata `poly.16-rc.2` (DMTP, BasinKV) | 4 poly releases behind |

Read the second row carefully, because it is the trap: `poly.16-rc.2` is the newest *PolyStrata*
label, but PolyStrata's own engine core has not moved past Strata `0.2.20`, so PolyStrata cannot
carry the Qwen3.8 kernels added in `0.2.21` to `0.2.32`. The newest engine available anywhere is
upstream Strata `v0.2.32` (`0.1.81`), which is what the Qwen4 tiers already run.

Inkling stays on PolyStrata deliberately: upstream's own `strata-inkling` measured **46.8 t/s**
against `strata-poly`'s 71.9 on `UD-Q4_K_XL` and ~113 on `GSQ-RCO IQ3_S` (2026-11-24 shootout,
`docs/inkling-2-mini-optimization.md` §6). Its newest features are DMTP (`--dmtp`) and BasinKV on
the poly.16 line.

## Not served, kept on purpose

| tree | version | why it is still on disk |
| :--- | :--- | :--- |
| `vendor/strata-lean` | `0.1.45` | archived fallback and bench reference; 18 local commits preserved on branch `strata-lean` + tag `strata-lean-v0145-archive` |
| `vendor/strata-q4` | `0.1.74` binary | its JSON configs are still what the Qwen4 tiers read, but their `exe` now points into `strata-q4-next`; the older binary is unreferenced |
| `vendor/strata-q4-next/strata`, `bin/strata` | `0.1.74` / `0.2.26` launcher | launcher shims; the served engine is the `components/shapes/q4_lite` build |
| `vendor/polystrata-lean/build-poly6`, `build-vision` | poly.6 / vision | previous cut and the CPU vision encoder |

## Stale pointer worth fixing

`vendor/strata-q4-next/components/control/active.json` records `0.1.78`, while the served configs
pin `cwd` to `components/control/0.1.82`. The JSON config is authoritative, so serving is correct,
but anything that reads `active.json` will report the wrong control version.

## Candidate under test

`vendor/strata-v0232-cand` is a clean worktree at upstream `v0.2.32` (engine `0.1.81`, `sm_89`,
Metal/SYCL not built) with two local deltas:

1. the external PLE shard exemption in `validate_split()` / the native dense loader (upstream's
   `ple_gguf_table_only()` is not consulted there, so a clean tree rejects the `Q8_0` table as
   shard 3 of 3), and
2. the 4x PCIe ASPM warmup in `probe_pcie_h2d_gbps()`.

It boots and serves the production Qwen3.8 config: `/v1/models` healthy, **682 MiB** VRAM free with
everything loaded against **599 MiB** on the served `0.1.66`.

### 2026-12-16 ladder: rejected on this box

Bracketed `base (0.1.66) → b:base (0.1.81) → base (0.1.66)` through
`bench-models/bench-strata-tuning-ab.sh`, production config, no build running.

| arm | tg_steady | spread | pp2k | pp8k | pp32k | io MB/token | slots | VRAM free | needle |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| `base` (0.1.66) | 59.07 | 14.3 | 950.9 | 1,567.0 | 1,492.8 | 3.03 | 2,667 | 684 MiB | pass |
| `b:base` (0.1.81) | **41.30** | 7.7 | 892.8 | **1,200.5** | 1,452.2 | **5.03** | 2,660 | 682 MiB | pass |
| `base` (0.1.66) | 57.50 | 7.0 | 947.7 | 1,570.6 | 1,658.8 | 2.43 | 2,667 | 684 MiB | pass |

The two controls agree within 1.6 t/s, so the ladder is valid for its conditions. Every arm reads
2.4 to 5.0 MB per token, far above this arch's ~5 KB/token design band, so the absolute numbers are
host-memory-bound rather than production figures. Relatively, `0.1.81` is **30% slower on decode**
and **23% slower on pp8k**, and it reads **67% more from disk per token**.

The mechanism is the host-memory difference below, measured on both builds under the same config:

| engine | VmRSS | RssAnon | RssFile | VmSwap |
| :--- | ---: | ---: | ---: | ---: |
| served `0.1.66` | 37.5 - 39.7 GB | 36.2 - 36.4 GB | 0.3 - 2.7 GB | 2.3 - 2.4 GB |
| candidate `0.1.81` | 41.4 GB | 41.3 GB | 0.07 GB | 2.8 GB |

`0.1.81` keeps ~5 GB more in anonymous host memory, and on a 64 GB box already at ~60 GB used that
comes out of the page cache holding the pack's streamed expert blobs. No flag exists to give it
back: `--help` is identical across the `--ram*`, `--resident*`, `--expert*`, `--mmap*` and `--ple-io`
options in both builds.

**Verdict: not promoted.** `0.1.81` needs a smaller resident host footprint, or a config change that
frees several GB, before it can be judged on speed here. Any ladder on this box must also run with
no concurrent build: an `nvcc -j6` build during the first attempt pushed MemAvailable to 1.3 GB and
produced a 46 t/s control row with a 31.9 t/s spread, which is a measurement of the disk, not the
engine.

## Closed: tail-skip and `--turbo` (2026-12-16)

The two "free decode" candidates that were still open are routing changes, and both are now measured
and rejected. Numbers and method are in `docs/inkling-2-mini-optimization.md` (last section).

- `strata-inkling` (0.1.81) `--turbo` **+1.2%** and `--turbo-max` **+7.8%** decode on its own `--bench`
  (85.6 -> 86.6 -> 92.3 t/s, medians of 3-4), against an engine already ~10% behind poly.12 on decode.
  `--turbo-max` nets out ~95 t/s, below the 97.84 served, at KL 1.3e-2 to 2.6e-2.
- `STRATA_ROUTE_TAIL_SKIP=7` and `=6` on the served poly.12: **no decode change** (98.53 / 98.84 / 98.65
  against a 98.04 control) because 2,892 of 3,072 experts are resident and the rule needs the same
  expert ranked >= 7 in every row of the window. It is already a known quality loser (`3733343d`,
  KL 0.003-0.006, `docs/strata-lean.md`), so it loses on both counts here.

Neither is promoted; no tier changes. Also established: `STRATA_FORCE_BLOCK_DRAFT=1` stopped being
load-bearing once upstream's `inkling2.hpp own_blocks()` covered the `drafts()` gate, so commits
`67048a33f` is a no-op on poly.12 and the remaining carry-forward patches are the PLE shard exemption
and the ASPM warmup.

## Closed: route tail skip on the Qwen3.8 plat tier (2026-12-16)

`STRATA_ROUTE_TAIL_SKIP` was the last open speed question for the plat tier, and it is a routing change:
it drops an expert outside VRAM that every token of a window ranks low. Measured on the served 0.1.66
build with a paired bracket, then gated teacher-forced against llama.cpp f16 on the same GGUF
(`logs/results/qwen38-tailskip-20261216/README.md`):

| arm | decode tok/s | vs control | top-1 vs llama.cpp f16 | delta |
| :--- | ---: | ---: | ---: | ---: |
| served (`=0`) | 51.97 / 52.40 | - | 93.57% / 93.74% (floor 0.17 pp) | - |
| `=7` | 57.37 (26 GiB budget) | +25% | 91.88% | -1.86 pp |
| `=6` | **68.53** | **+32%** | 91.59% | -1.98 pp |

The speed is real and large. The cost is about 1.9 points of top-1 at both rungs, 4.5 binomial standard
errors over the floor, so it fails the accuracy gate. **Not promoted**; `3733343d` stands and the tier
keeps `STRATA_ROUTE_TAIL_SKIP=0`. Rank 7 costs the same as rank 6 within its standard error, so upstream's
"only 7 is measured" does not buy back the accuracy here.

By-product, and the first quality number this tier ever had: the served build reads **93.6% top-1**
against same-GGUF llama.cpp f16 over 4,088 positions, with 0.17% of picks outside the reference top-5.
The reference is reproducible with `bench-models/qwen38-kld-ref.sh`; chunks and the 1.0 GB reference stay
at `/mnt/dev/kld-tmp/qwen38/`.

Second by-product: `--resident-budget-gib` is the knob behind the host-RAM question above. Pinning 26 GiB
instead of the automatic ~29 to 32 GiB drops the baseline to ~45 t/s but frees several GB, and the tail
skip then recovers past the auto-budget baseline. Skipping a cold expert costs less than holding it in
RAM, so the pairing `--resident-budget-gib 26` plus a skip is faster than either alone. Both are gated on
the same accuracy bill, so neither is promoted today.

**Still open on this thread:** the matched-budget bracket, `0.1.66` against `0.1.81` with the same
`--resident-budget-gib`, to prove whether the candidate's 30% decode loss is the engine or its larger
automatic budget. It needs about 40 GiB of free RAM and was deferred on 2026-12-16 (the box had 6.3 GiB
available, 0.4 GiB free, zram holding 28.6 GiB; the arm read 9.13 t/s and is marked `void` in
`logs/results/strata-tuning-ab.jsonl`). Command:

```bash
FORCE=1 L3MS_GPU_ALLOW='hex' BUDGET_GIB=26 ARMS='bgib b:bgib bgib' \
  ENGINE=$PWD/vendor/polystrata-lean/build/strata \
  ENGINE_B=$PWD/vendor/strata-v0232-cand/build/strata \
  bash bench-models/bench-strata-tuning-ab.sh
```

## Where our engine patches live (reconciled 2026-12-29)

Every local change belongs on a branch or archive tag of one of our forks. A tree in `vendor/` is only a working copy.

| Engine | Home | Branch or archive |
|---|---|---|
| `adastrata` integration, all three targets (`strata`, `strata-poly`, `strata-nemochonk`) | `carteakey/adastrata` | [`develop`](https://github.com/carteakey/adastrata/tree/develop) (`vendor/adastrata-integration`), [consolidation guide](adastrata-consolidation.md) |
| Strata / PolyStrata lean baseline (Qwen3.8, Inkling) | `carteakey/adastrata` | [`polystrata-lean`](https://github.com/carteakey/adastrata/tree/polystrata-lean) (`vendor/polystrata-lean`, default branch) |
| Strata `ncx` (NemoChonk IQ3_S, text and images) | `carteakey/adastrata` | Archived tags under `archive/2026-12-29/`: [`ncx-0244`](https://github.com/carteakey/adastrata/tree/3f4f6c0646f56ebc2471355a9664f97252bed416) (daily vision 0.2.44), [`ncx-0242-topk`](https://github.com/carteakey/adastrata/tree/53345377813255cb77a4e8ab5d06c9fe0c1c7c8a) (served text fallback), [`ncx-0244-11861`](https://github.com/carteakey/adastrata/tree/5a3b8b8c850b10e4cdcb0ed6721fdb2a77a640c0) (image cancellation/batching), [`bench-ncx-11742`](https://github.com/carteakey/adastrata/tree/3632e84326cf210a793255b0faba40a29b09145c) (two-slot experiment), [`ncx`](https://github.com/carteakey/adastrata/tree/31c271293805d6444df2b3abc5bba387418a4750) (0.2.42 history) |
| External Strata packages (Qwen4, Glimmer) | Upstream `Niko1221/Strata` packages | Installed binaries + controls in `vendor/strata-q4-next` (`0.1.97`) and `vendor/strata-glimmer` (`0.1.90`); checked via `profiles/rtx4070-12gb/` |
| MegaChonk (NemoChonk MXFP4) | `carteakey/megachonk` | `megachonk-v2.1.0-ada`; mixed IQ types: `local/iq-mixed` |
| Older `adastrata` experiments, not served | `carteakey/adastrata` | Archived under `archive/2026-12-29/local/*` (`nc-iq3s-fast-cpu`, `nc-mxfp4-cand`, `poly16-force-block-draft`, `v0.2.32-external-ple`, `v0.1.30-thp`) |
| llama.cpp trees | patch files | [`logs/results/local-engine-patches-20261224/`](../logs/results/local-engine-patches-20261224/README.md) |

`carteakey/strata-lean` is archived; do not push there.

**Upstream tracking and audits (do not rebase wholesale):** track both upstreams locally in `vendor/adastrata-integration` via `tools/sync-upstream.sh` (`upstream/main` for PolyStrata pinned at `3649b66fa`, `strata-upstream/main` for Strata pinned at `464a7bde8`), rank Ada `sm_89` candidates with `tools/audit-upstream.sh`, and check local patch coverage with `tools/check-patches.sh`. See [consolidation guide](adastrata-consolidation.md) and the [adastrata maintenance plan](https://github.com/carteakey/adastrata/blob/develop/docs/ADA_MAINTENANCE.md).
