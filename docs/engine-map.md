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
| `qwen4-35b-a3b` | `strata-q4-next/components/shapes/q4_lite/engine/0.1.81-linux-x86_64-cuda-cuda13/strata` | **0.1.81** | 0.1.82 | `strata-q4-next/strata-qwen4-35b-a3b-iq3xxs-df2-k8v4.json` |
| `qwen4-35b-a3b-q4` | same | **0.1.81** | 0.1.82 | `strata-q4/strata-qwen4-35b-a3b.json` |
| `qwen4-35b-a3b-vision` | same | **0.1.81** | 0.1.82 | `strata-q4/strata-qwen4-35b-a3b-vision.json` |
| `qwen4-35b-a3b-loop` | same | **0.1.81** | 0.1.82 | `strata-q4/strata-qwen4-35b-a3b-loop.json` |
| `qwen38-flash-next-plat` | `polystrata-lean/build/strata` | **0.1.66** | poly.12 | `polystrata-lean/strata-ud-iq2_xs-ple_q8.json` |
| `qwen38-flash-next-plat-vision` | `polystrata-lean/build/strata` | **0.1.66** | poly.12 | `polystrata-lean/strata-vision-ple_q8.json` |
| `qwen38-flash-next-plat-abliterated` | `polystrata-lean/build/strata` | **0.1.66** | poly.12 | `polystrata-lean/strata-sc117-iq3_xxs-ple_q8.json` |
| `qwen38-flash-next-plat-abliterated-vision` | `polystrata-lean/build/strata` | **0.1.66** | poly.12 | `polystrata-lean/strata-sc117-vision-ple_q8.json` |
| `inkling-2-mini` | `polystrata-lean/build/strata-poly` | **0.1.66** (poly engine) | poly.12 | `polystrata-lean/polystrata-inkling2-iq3s-256k.json` |
| `qwen38-flash-next`, `-exp`, `-vision` | `llama.cpp-master/build/bin/llama-server` | build 13300 | - | llama.cpp |
| `gemma-4-26b-qat`, `gemma-4-26b-qat-mtp` | `llama.cpp/build/bin/llama-server` | build 13300 | - | `vendor/llama.cpp` → `llama.cpp-master` |
| `humanizer-12b`, `qwen4-35b-a3b-llama`, `vllm-d3-*`, `cloudflare-clef-flash` | `llama.cpp-master/build/bin/llama-server` | build 13300 | - | llama.cpp |
| `embeddinggemma-2` | `llama.cpp-master/build/bin/llama-server` (E-cores) | build 13300 | - | llama.cpp |
| `liquid-d1-2b` | `llama.cpp/build/bin/llama-server` | build 13300 | - | llama.cpp |
| `kokoro-82m` | `audio.cpp-v0.9.6/build/bin/audiocpp_server` | v0.9.6 | - | audio.cpp |
| `ace-step-1.5` | `acestep.cpp/build/ace-server` | ace-step-1.5 | - | acestep.cpp |
| `nemotron-3.5-transcribe`, `cohere-transcribe-2.0` | `~/.local/share/lytte-nemotron/runtime/speech` | speech.cpp | - | speech.cpp |
| `comfyui_auto` | ComfyUI | v0.46.3 | - | ComfyUI |

## Lineage: which upstream each engine follows

| our engine | upstream | our version | upstream newest (2026-12-16) | gap |
| :--- | :--- | :--- | :--- | :--- |
| Qwen4 tiers (all four) | `Niko1221/Strata` | **0.1.81** (`v0.2.26` package) | `v0.2.32`, engine `0.1.81` | **current** |
| `qwen38-flash-next-plat` family | `simplexai-labs/PolyStrata` (our lean cut) | **0.1.66** = poly.12, core Strata `0.2.20` | Strata `v0.2.32` engine `0.1.81`; PolyStrata `poly.16-rc.2` (core still `0.2.20`) | **11 engine releases behind** |
| `inkling-2-mini` | `simplexai-labs/PolyStrata` (our lean cut) | `strata-poly` poly.12 | PolyStrata `poly.16-rc.2` (DMTP, BasinKV) | 4 poly releases behind |

Read the third row carefully, because it is the trap: `poly.16-rc.2` is the newest *PolyStrata*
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
everything loaded against **599 MiB** on the served `0.1.66`. It is **not promoted**. Two open
questions from the 2026-12-16 run: it held **42.3 GB host RSS** while serving (the box went to
61 GB used with 32 GB swap), which invalidated that ladder, and it still needs the teacher-forced
quality gate.
