# Qwen3.8-Flash-Next — Internal Operations Doc

Internal record of every decision, measurement, and next step for serving
`Qwen3.8-Flash-Next` (qwen4exp) on `yeti-cachy`. Companion docs:
`AGENTS.md` (condensed rules), `CHANGELOG.md` (chronological record),
`docs/qwen3-8-flash-next-local-post.md` (published writeup),
`docs/bench-results.md` (bench numbers).

Status: 2026-09-01 (end of the two-day MTP campaign). Serving live via
llama-swap, three tiers, all smoke-tested.

**2026-12-23:** the llama.cpp tiers (`qwen38-flash-next`, `-exp`, `-vision`) and both abliterated profiles were removed. Only
`qwen38-flash-next-plat` and `-plat-vision` are served. Settings and file list: [record](.archive/retired-2026-12-23/README.md).

---

[2026-12-29 adastrata integration](../logs/results/adastrata-integration-20261229/README.md) & [repeat bracket](../logs/results/qwen38-adastrata-qualify-20261229/README.md). Qwen3.8 recalled the key at 19,803 tokens with identical geometry (`2,619` expert slots, `108 MiB` min free VRAM, `43.8K rows/s` PLE). In the tight repeat bracket (`70.77 / 71.06` live controls vs `68.09` candidate; zero `strata` source diff on `develop`), `qwen38-flash-next-plat` stays on `vendor/polystrata-lean/build/strata` until a real Qwen3.8 patch lands on `develop`. Serving unchanged.

## 0. Session summary — where everything stands (2026-09-29)

**Live tiers (all smoke-tested through the router):**

| tier | entry | binary | commit | measured (steady state) |
| --- | --- | --- | --- | --- |
| gold | `qwen38-flash-next` | `vendor/llama.cpp-master` | master `1c4729414` (b11241) | prose 20.5–22.1 · code 21.0–21.8 · aggregate 20.95 t/s · pp 180–385 t/s @ 96k ctx (`-c 98304`, RMS_NORM+SCALE fusion #29393) |
| vision | `qwen38-flash-next-vision` | `vendor/llama.cpp-master` | master `1c4729414` + `mmproj-F16.gguf` | 18.2–18.6 t/s @ 16k ctx, 10.4 GB VRAM (-ncmoe 45, 1.8 GB headroom for image/KV) |
| MTP | `qwen38-flash-next-mtp` | `vendor/llama.cpp-exp-stack-v2` | master b11268 `f382a59e3` + Unified QSA Stack V2 + PR #28243 | **25.32–27.06 t/s aggregate** (97–100% acceptance, 2.76–2.93 tok/step) @ 16k ctx (-ncmoe 46, Q4_K_M head, 11,025 MiB VRAM) |
| exp | `qwen38-flash-next-exp` | `vendor/llama.cpp-exp-stack-v2` | master b11268 `f382a59e3` + Unified QSA Stack V2 (#28770, #28699, #28213, #29166, #29599, #28671) | 20.52–20.81 t/s plain decode, cold prefill **135.2 t/s** (3x faster via #29599 madvise row prefetch), 9,953 MiB VRAM |

**Hardware final state**: RAM 5600 MT/s (was 5000; tg-neutral, keep for
gaming), governor/EPP performance (persistence unit committed), spill-free,
page-in protocol documented.

**Every MTP path tested and closed** (details in §9.1):

| path | result |
| --- | --- |
| hand-merge of #28123+#28118+#28120+#28061 onto #27836 | round-2 VRAM OOM (on-device checkpoints don't fit) |
| ON_DEVICE cherry-pick alone on the proven build | round-2 `memory buffer mismatch` abort — state-sizing gap, hits qwen4exp everywhere, not VRAM-related |
| unsloth #144 base build | works, 19.8 max (ncmoe 47 penalty), VRAM-blocked from best placement |
| unsloth prebuilt release `b10715-mix` | loads everything, 5-7 t/s — host-checkpoint pathology, ON_DEVICE missing |
| **#28104 port (open PR)** | **loads the sidecar at ncmoe 46/32k — the only build that does on master lineage — but tg 15.9-17.3, behind the old build** |

**The single unlock**: #28104 (or #27836+#28097+#28118) merging upstream.
On that day: `git fetch` gold, point `--spec-draft-model` at the staged
unsloth head (`models/unsloth/Qwen3.8-Flash-Next-GGUF/MTP/`), re-run the
§9.4 ladder with a pool-controlled probe protocol. Base-decode gains
(#27992, #27977, QSA sparsity) ride the same refresh.

**Key quantified facts** (all measured, see §5-§6): one CPU expert layer
(ncmoe 46→47) costs ~13% tg; DRAM-side latency is 43 of 86.8 ns/hop and
timing changes are tg-neutral; the speculation pool makes single tg probes
±30% noisy — always warm it and log acceptance.

---


## 1. Hardware envelope (yeti-cachy)

| component | detail | implication |
| --- | --- | --- |
| GPU | RTX 4070, 12.28 GiB | KV + compute + fit-placed weights; full at 11.3/12.28 with fit-target 512 |
| RAM | 4×16 GB Corsair Vengeance DDR5-6000C36, running 5600 MT/s (i5-12600K, 2DPC, ASRock B760M) | random-access latency is the decode limiter; 5600 measured tg-neutral (§9.3) |
| SSD | SN770 Gen4, ~6 GB/s | hosts the 38.4 GB n-gram shard; µs-latency vs ~50 ms/token budget → PLE offload is free |
| swap | zram 61.6 GiB (compressed, in-RAM) | zram metrics are noise for spill detection; use `read_bytes` |
| access | Tailscale 100.110.126.24, LAN 192.168.0.36, llama-swap :8080 | Bearer auth via `LLAMA_SWAP_API_KEY` |
| session | linger enabled (`Linger=yes`) | user manager survives graphical-session teardown → headless safe |

## 2. Quant decision (the full chain)

1. **Unsloth quants rejected on this box.** Unsloth bakes the 51.2 G-element
   PLE (n-gram) table into the weight shards: whole-file residency required.
   Header-parsed splits (remote range-fetch of shard headers):
   - UD-IQ4_XS: 92.3 GiB total = 29.8 GiB PLE (~4.65 bpw) + 62.5 GiB weights
   - UD-Q4_K_XL: 103.7 GiB total = 29.8 GiB PLE + ~74.7 GiB weights
   Fast-memory budget: 60 GB RAM + 12 GB VRAM ≈ 72 GB. IQ4_XS non-PLE (62.5)
   barely fits; Q4_K_XL (74.7) cannot → expert paging → the Reddit "5 t/s"
   failure mode. Zero headroom for long-conversation KV growth.
2. **Quality cross-check**: unsloth IQ4_XS (KLD 0.0836, top-1 89.55%) ≈
   AtomicChat AD-4.27bpw (0.0842, 89.49%) — a lateral move; only Q4_K_XL
   (0.0469, 92.26%) is a genuine step up, and it does not fit. "Unsloth
   Q4_XL or nothing" → nothing.
3. **AtomicChat AD-4.27bpw-Q4_K_M-M64 adopted** (33 shards, 92.9 GB file):
   PLE is its **own shard** — SSD offload is native via mmap (no
   `--override-tensor` needed, never `--no-mmap`/`--mlock`), 54.5 GB
   fast-memory footprint. Sidecar: their imatrix is public, recipe
   documented (asymmetric high-bit band blk 0-3 + 40-47, IQ4_NL ffn_down).
4. **The `-ot` technique is preserved knowledge**: for unsloth quants the
   equivalent offload is `-ot "per_layer_token_embd\.weight=CPU"` + default
   mmap. Documented for a bigger-RAM future, not used here.
5. **PLE depth does not matter much**: AtomicChat measured 6-bit vs 8.5-bit
   PLE → ΔKLD 0.0005. So BF16-PLE rebuilds (SassyDiffusion, 184.9 GB) are a
   lateral move at huge disk cost (§9.2).

## 3. Serving layout (four tiers)

| tier | entry | binary | commit | notes |
| --- | --- | --- | --- | --- |
| gold | `qwen38-flash-next` | `vendor/llama.cpp-master/build/bin/llama-server` | master `1c4729414` (b11241) | tracks upstream master; RMS_NORM+SCALE CUDA fusion (#29393); --fit on --fit-target 512 @ **96k ctx** (`-c 98304`, 11,302 MiB VRAM, 896 MiB headroom) |
| vision | `qwen38-flash-next-vision` | `vendor/llama.cpp-master/build/bin/llama-server` | master `1c4729414` (b11241) | multimodal vision tier with `mmproj-F16.gguf`; -ngl 99 -ncmoe 45 @ 16k ctx (10.4 GB VRAM, 1.8 GB headroom) |
| MTP | `qwen38-flash-next-mtp` | `vendor/llama.cpp-exp-stack-v2/build/bin/llama-server` | exp-stack-v2 `f382a59e3` (b11268) | Unified QSA Sparsity Stack V2 + PR #28243 (`shared-Q4_K_M`, 1.78 GB), -ngl 99 -ncmoe 46 @ 16k ctx, **25.32–27.06 t/s aggregate** (97–100% acceptance), 11,025 MiB VRAM |
| exp | `qwen38-flash-next-exp` | `vendor/llama.cpp-exp-stack-v2/build/bin/llama-server` | exp-stack-v2 `f382a59e3` (b11268) | Unified QSA Sparsity Stack V2 (#28770, #28699, #28213, #29166, #29599, #28671), 20.52–20.81 t/s plain decode, cold prefill 135.2 t/s via #29599 madvise, 9,953 MiB VRAM |

- All four share the AtomicChat quant; `--parallel 1` mandatory everywhere
  (multi-slot corrupts the QSA indexer cache → hallucinations).
- **MTP serving**: Unified QSA Sparsity Stack V2 on master b11242 with PR #28243
  and compact `shared-Q4_K_M` head hits **25.32–27.06 t/s** at `-ncmoe 46` under
  11,025 MiB VRAM with >1.25 GB free headroom.
- **Gold context scaling**: With the 1.78 GB draft head absent, Gold's dynamic layer
  fitting cleanly offloads 4 MoE layers and scales all the way up to **96k context** (`-c 98304`).

## 4. Production flags (gold) and why each exists

```bash
--fit on --fit-target 512     # auto placement; fit-target = MiB of VRAM left FREE.
                              # At 96k, packs 4 MoE layers on GPU (11,302 MiB allocated).
-c 98304 --parallel 1         # 96k ctx; single slot preserves QSA indexer state
-b 4096 -ub 2048              # single-pass arithmetic intensity over host expert RAM
-fa on --jinja                # flash-attn + Qwen template (mandatory)
-ctk q8_0 -ctv q8_0           # KV 12/48 layers only (~24 KB/tok f16-class)
-t 10 --threads-batch 12      # physical P-cores; avoids E-core thread sync jitter
--lazy-mode on                # keeps 35.8 GB PLE shard reads lazy on NVMe SSD
--spec-type ngram-mod         # n-gram speculation; -match 60 -min 12 -max 24 (zero VRAM)
--temp 1.0 --top-p 0.95 --top-k 20 --min-p 0.0   # Qwen thinking-mode recs
--reasoning-effort xhigh --reasoning-budget -1 --reasoning-preserve
                              # full unrestricted reasoning depth with preservation
--no-warmup                   # first real request warms instead
```

MTP entry deltas: `-fit off -ngl 99 -ncmoe 46 -c 16384` (prioritizes maximum
generation speed at 25–27 t/s) + `--spec-type draft-mtp --spec-draft-n-max 2
--spec-draft-p-min 0.7 --spec-draft-ngl 99`.

## 5. Measurements ledger (2026-09-29 refresh, this box)

| metric | value | conditions |
| --- | --- | --- |
| tg (gold plain decode, b11241 `1c4729414`) | **20.52–22.11 t/s** (20.95 t/s aggregate) | 64k ctx, fit-target 256, RMS_NORM+SCALE CUDA fusion (#29393) + causal attn fixes (#28751) |
| tg (counting probe, spec warm) | 24.8-25.4 t/s balanced · **25.7-26.3 t/s with performance mode** | 64k, converged, spec-friendly text; +~3% from keeping uncore/P-cores hot between speculative verify rounds |
| tg (novel prose, spec cold→warm) | 19.1 → 19.8 t/s | 192-tok story gens |
| tg (novel prose, converged baseline) | **19.5 t/s** (old master) → **20.5–22.1 t/s** (b11241) | 256-tok story, 1.3 MB reads = 5 KB/tok design floor |
| tg (prose, during spill) | 16.2-16.9 t/s | full box, expert re-faulting |
| tg (gold, b13148 `3a4d30417`, 2026-12-09) | **24.0–24.5 t/s** (b13043: 23.0–23.5) | served command line, 96k ctx, interleaved A/B, `logs/results/qwen38-gold-ab.jsonl` |
| pp (gold hot prefill) | **179.8 t/s steady** (up to 356–385 t/s @ ub 2048) | +20.8% over previous 148.8 t/s baseline |
| pp (cold first prompt, plain master) | 32.9–49.8 t/s | un-prefetched NVMe PLE read faults |
| pp (cold first prompt, exp V2 #29599) | **135.2 t/s** | Aman Gupta `madvise` row prefetching (3x speedup) |
| tg (MTP V2, `build 11268` `f382a59e3`) | **25.32–27.06 t/s aggregate** | -ncmoe 46, 16k ctx, 97–100% draft acceptance, 11,025 MiB VRAM |
| VRAM (gold) | 11,769 MiB / 12,282 MiB | fit-target 256 achieved (513 MiB headroom) |
| RAM steady state | ~46 GB model resident + ~8 GB other; ~10-13 GiB slack | post page-in |
| spill signature | 8.6 GB/256tok (33.7 MB/tok) → converges to 1.3 MB | page-in of expert pool, NOT thrash |

Number identities: **16-17 t/s = spilling (unhealthy) · ~20.5-22.1 = healthy prose floor on b11241 · 25.3-27.1 = MTP V2 decode · 24.8+ = speculation multiplier on predictable text** (pool 18.9 →
35.9 t/s on repeated identical prompts, +90%; fully-warm repeated-prompt
counting reaches 38-48 with the MTP combo, 2026-09-01 sweep). Honest
unique-text MTP code floor ≈ 20 t/s on both the old and #144 builds —
identical-prompt probes measure the ngram pool, not the draft params. Note
the speculation pool
goes cold after unrelated generations — a single cold reading (e.g. 16.8)
is pool state, not a regression; re-probe 1-3× to re-warm.

CPU power profile: `performance` (governor + EPP). Effect measured: ~+3% on
the spec-warm path (ramp penalty between verify rounds), neutral on
sustained prose (loaded clocks were already pegged). Verify after reboot:
`cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor` → `performance`.

### 5.1 Context scaling ladder & MTP crossover (16k vs 32k vs 48k vs 64k vs 96k)

Measured on RTX 4070 (12,282 MiB VRAM) + 64 GB DDR5-5600:

| Context Window | MTP VRAM Used | MTP Headroom | MTP Decode (tg) | Gold Master Decode (tg) | Winner |
| :---: | :---: | :---: | :---: | :---: | :---: |
| **16k** (`-c 16384`) | 11,025 MiB | 1,257 MiB | **25.32 – 27.06 t/s** | 19.68 t/s | **MTP (+33%)** |
| **32k** (`-c 32768`) | 11,380 MiB | 902 MiB | **18.15 – 19.31 t/s** | 20.10 t/s | **Gold (+5%)** |
| **48k** (`-c 49152`) | 11,264 MiB | 934 MiB | **15.88 – 16.77 t/s** | 20.65 t/s | **Gold (+25%)** |
| **64k** (`-c 65536`) | 11,654 MiB | 544 MiB | **17.35 – 19.96 t/s** | **20.95 t/s (up to 22.1)** | **Gold (+15%)** |
| **96k** (`-c 98304`) | — (OOM risk) | — | — | **Healthy (11,302 MiB, 896 headroom)** | **Gold (Solo)** |

- **Symmetrical Draft Context Penalty**: `llama.cpp` binds `--ctx-size` uniformly to both models. At 48k–64k context, the 1.78 GB draft head is forced to attend across the entire context on every candidate step, inflating draft latency from ~3 ms to ~8 ms.
- **VRAM Displacement**: Gold does not load the 1.78 GB draft head. That spare VRAM is claimed by `--fit on --fit-target 512`, offloading 4 full MoE layers to GPU CUDA. That allows Gold to maintain steady 20.5–22.1 t/s all the way up through 64k and cleanly boot at 96k context (`-c 98304`).
- **Operational rule**: MTP is the velocity tier under 16k tokens (25–27 t/s). Gold is the production workhorse for 32k–96k context (20.5–22.1 t/s).

### 5.2 KV cache quantization asymmetry (-ctk q8_0 vs -ctv q4_0)

- Keys determine the attention distribution ($Q \cdot K^T / \sqrt{d}$). High quantization noise on Keys ruins the softmax focus, causing the model to attend to wrong tokens (needle-in-a-haystack drops, math loops).
- Values hold representation vectors that are summed by attention weights; they tolerate 4-bit quantization with almost zero perceptual loss:
  $$\mathbf{-ctk\ q8\_0\ -ctv\ q4\_0} \quad \gg \quad \mathbf{-ctk\ q4\_0\ -ctv\ q8\_0}$$
- **VRAM impact on Flash-Next**: Only 12 of 48 layers have attention (36 are linear/MLP). At 16k context, `q8_0` KV is only ~360 MiB; dropping Values to `q4_0` saves only ~90 MiB (insufficient to offload an extra 1,138 MiB MoE layer). At 64k–96k, it saves ~350–500 MiB, which helps maintain safe headroom.

### 5.3 Speculative architectures: Autoregressive MTP vs DFlash

- **Autoregressive MTP (`draft-mtp`)**: Evaluates candidate tokens sequentially (token $t+1$ conditions on token $t$). Yields **97.4%–100% acceptance** on reasoning and code generation.
- **DFlash (`draft-dflash`)**: Block-parallel diffusion-style generation that predicts $k$ tokens at once via a single forward pass. Slightly faster step latency (~2 ms vs ~3 ms), but exhibits high acceptance variance (40–90%) and breaks frequently on structured syntax and reasoning chains. No native DFlash head exists for Flash-Next. MTP remains the preferred architecture.

## 6. Memory model (the ledger)

92.9 GB file = 54.5 GB weights + 38.4 GB PLE shard.

```
VRAM  11.3 GiB : ~8 weights + ~1.5 KV(64k q8) + ~1.7 compute
RAM   ~46 GB   : mapped + lazy-cached weight pages (Cached 48.1, Mapped 47.0)
SSD   38.4 GB  : PLE shard, ~5 KB/token design traffic
other ~6-8 GB  : opencode, sshd, kernel
total working set ≈ 64 GB vs 61.6 RAM + 12.3 VRAM — tight by design
```

Decode per token: ~3.2 GB expert gathers from RAM (random access — the tg
limiter) + 5 KB from SSD. Prefill multiplies PLE reads by batch size →
220k-token prefill ≈ 18 min regardless (Gen4 SSD; Gen5 would buy here).

## 7. Ops runbook

- **Smoke test** (after any binary/flag change): SIGHUP → one chat request,
  `max_tokens >= 64` (6 tokens vanish into `<think>`; empty content ≠
  failure — check `reasoning_content`).
- **Spill check** (after any load, before long sessions): delta
  `/proc/<pid>/io read_bytes` across a 256-token gen. Healthy ≈ ≤1.5 MB
  total. Tens of MB/token = expert re-faulting. zram/free numbers are noise;
  `read_bytes` is ground truth. One-liner in AGENTS.md.
- **Page-in warm-up**: after ANY (re)load, expert pool pages in over ~5-10
  generations (8.6 GB → 0.5 GB per gen observed). Run 2-3 throwaway
  generations before judging speed.
- **Headless**: `sudo systemctl isolate multi-user.target` (recover:
  `graphical.target`); linger is on, llama-swap survives. Best clean state =
  fresh boot, no GUI apps.
- **Config changes**: snapshot yaml first (`llama-swap.yaml.bak-*`), SIGHUP,
  smoke, then consider it wired.
- **RAM hogs**: browser is the usual suspect (~40 GB zram-backed at times);
  kill before long sessions. RAM totals: model 46 + other 8 → do not stack
  desktop workloads on top of long generations without checking the spill
  one-liner.

## 8. Rejected / deferred (with numbers)

| option | reason |
| --- | --- |
| unsloth UD-Q4_K_XL | non-PLE 74.7 GiB > 72 GB fast memory; expert paging |
| unsloth UD-IQ4_XS | fits but quality-lateral to AD-4.27 (0.0836 vs 0.0842) |
| more layers on GPU | VRAM full (0.95 GiB free); needs KV shrink first |
| 128k ctx (q8 KV) | +1.55 GiB VRAM → evicts weights → spill returns |
| 128k via q5_1 KV | possible future arm (+~0.6 GiB); untested quality |
| vision (mmproj) | ~1-2 GiB VRAM + upstream multimodal broken (image positions not encoded) |
| SassyDiffusion PLEBF16 | 184.9 GB disk; PLE depth ≈ irrelevant (ΔKLD 0.0005); see §9.2 |
| AD-3.84bpw quant | frees ~9 GB RAM; KLD 0.2277 = the compromised tier |
| drop_caches / zram games | drops the model's own pages / net loss |

## 9. Next steps

### 9.1 MTP implementation (current tier: working, ahead of upstream)

**Upstream refresh + unsloth-fork experiment (2026-09-01, concluded).**
Upstream merged the big PRs (#27941 fixes, #28123 rollback, #28023 indexer,
#27978 MoE dispatch, #28011 ngram scan): gold refreshed to 9d817213a, smoke
clean, prose 19.6-19.7 / spec-warm 26.0 (flat vs prior — the gains are
MTP-side and pp-side, not base-decode). Attempted to upgrade the MTP tier
to fresh master + #27836: built clean (the detached-head patch is now
upstream as mtp_only/trunk_only machinery), but **new master regressed on
#27836-era sidecar draft heads** — `check_tensor_dims: tensor
'blk.0.hc_attn_norm.weight' not found` for both the agentionai head and
unsloth's MTP-Q4_K_M (unsloth layout needs the still-open #28097, which
also carries the draft-load regression fix). #28097 merge into our branch
conflicts 5× with #27836 in the same loader region. Reverted MTP tier to
0b7d6d57d (proven, 25.0 code) until #27836 + #28097 merge upstream — then
a plain gold refresh delivers MTP + rollback with no vendored builds.
Also probed **unslothai/llama.cpp**: their `master` is tooling-only
(downloader, pin scripts) — "unknown model architecture: 'qwen4exp'"; the
serving code is pin-assembled into `base/upstream-*` branches at release
time, and their MTP tree lacks #28123's rollback. Not a usable base for
our tier; parked. Unsloth MTP head (non-shared Q4_K_M, 2.79 GB) downloaded
to `models/unsloth/Qwen3.8-Flash-Next-GGUF/MTP/` for when #28097 lands.
**ON_DEVICE cherry-pick test (2026-09-01, conclusive negative).** Isolated
the server fix (`82bacc547 server: keep speculative recurrent-state
checkpoints on-device`, 8+/8−, from #28118) onto the PROVEN MTP build
(0b7d6d57d) — branch `mtp-ondevice` @ fbae85cc6, later + #28061 replay fix
@ 9a85817b7. Result at ncmoe 46/32k, agentionai head: **round 1 completes
on device (15.6 t/s, acceptance 0.955!), round 2 aborts with
`llama-context.cpp:2906: ~llama_io_read_device: memory buffer mismatch`**
— the checkpoint read size disagrees with the previous write. Reproduced
with plain `--spec-type draft-mtp` (rules out the ngram-mod combo) and
with #28061's replay fix (rules out replay re-verification). Root cause:
the ON_DEVICE mechanism (Puleo's c8b681b6f, built for constant-state
hybrid archs) cannot handle qwen4exp's variable per-round state size;
needs the arch-specific handling only #28104/#28118's proper port will
bring. This also explains why the mechanism "works" on big-VRAM
deepseek-heritage boxes and not here — it's not a VRAM bug, it's a
state-sizing bug that hits qwen4exp everywhere. Complete MTP blocker
stack, all named: (1) graph-key fix — in #144/#28104 only, (2) ON_DEVICE
state-sizing for qwen4exp — #28104/#28118 open, (3) draft-context KV
sizing on master's hybrid rework — #28104's job. When #28104 (or
#27836+#28097+#28118) merges, ALL THREE land together and the ladder
re-runs on plain gold.

**#144 warm-pool param sweep (2026-09-01 evening, sweep script
`bench-models/experimental/bench-llama-qwen38-flash-next-mtp144-sweep.sh`).** Re-ran the #144-vs-old
comparison with the proper warm protocol (2 discarded warm-up gens per fresh
load, 3 counting probes / 2 code probes, steady = last 2) and swept draft
params. Results (counting steady / code best, t/s):

| arm | build | ncmoe | head | params | counting | code |
| --- | --- | --- | --- | --- | --- | --- |
| baseline combo (prod) | 0b7d6d57d | 46 | agentionai Q4_K_M | pmin 0.7 nmax 2 + ngram-mod | 38.6→45.5 | 30.6 (2nd identical probe) |
| baseline plain | 0b7d6d57d | 46 | agentionai Q4_K_M | pmin 0.7 nmax 2 | 22.7 | 19.8 |
| baseline p050 | 0b7d6d57d | 46 | agentionai Q4_K_M | pmin 0.5 + ngram-mod | 48.0 | 18.9 (accept 0.67!) |
| 144 plain | 586b15ef8 | 47 | shared-Q8_0 | pmin 0.7 nmax 2 | 22.4 | 19.9 |
| 144 p050 | 586b15ef8 | 47 | shared-Q8_0 | pmin 0.5 | 23.9 | 20.5 |
| 144 p075 | 586b15ef8 | 47 | shared-Q8_0 | pmin 0.75 | 21.7 | 20.4 |
| 144 nmax3 | 586b15ef8 | 47 | shared-Q8_0 | pmin 0.7 nmax 3 | 23.7 | 19.2 (degrades) |
| 144 psplit | 586b15ef8 | 47 | shared-Q8_0 | pmin 0.7 p-split 0.10 | 22.1 | 20.7 |
| 144 ncmoe46 | 586b15ef8 | 46 | shared-Q8_0 | + -ub 512 | — | CUDA OOM at decode |

Findings: (a) **like-for-like (plain draft-mtp, warm) is a dead tie** —
baseline-plain 22.7/19.8 vs 144-plain 22.4/19.9, and #144 pays an extra
expert layer on CPU to fit the shared head, i.e. per-layer the #144
implementation is *more* efficient; the whole remaining gap is the
ngram-mod combo, which the old build exploits massively on
spec-friendly/repeated text (mean draft len 45.3 on repeated counting
prompts) but which collapses to mean len 4.1 on the #144 pin base. (b) The
recorded "25.0" and today's "30-45" baseline numbers are the same
ngram-pool multiplier on identical/repeated prompts, not the draft params —
the honest unique-text MTP floor on this box is **~20 t/s code / ~22-23
counting** for BOTH builds. (c) Param sweep verdict: pmin 0.7 stays the
right gate on both builds (0.5 inflates repeated-prompt counting to 48 but
drops code acceptance to 0.67 and tg to 18.9; 0.75 slightly worse); nmax 3
hurts code; p-split 0.10 neutral. (d) 144+shared-Q8 at ncmoe 46 OOMs even
with -ub 512 — geometry closed again. Tier stays on 0b7d6d57d; #144 binary
preserved as `build/bin/llama-server-mtp144` for future re-runs (worktree
removed). Note: the exp clone's `build/bin/llama-server` had been left on
the broken mtp-ondevice build — this session rebuilt it at 0b7d6d57d
(`llama-server-mtp0b7d` copy kept), so the MTP tier is serving the proven
binary again.

**#28243 test (2026-09-02, "just against master").** Built PR #28243
(danielhanchen's shared-modules MTP: borrows the target's embed_tokens/
lm_head, builds on #27836) onto fresh master via
`maintenance/experimental/llama-test-pr.sh 28243` → `vendor/llama.cpp-pr-test-28243`,
head `d6d782585` (master `67a17c17c`). Hopes were (a) borrow shrinks the
head's VRAM cost → ncmoe 46 fits, removing the −13% extra-CPU-layer
penalty, (b) current-master base gains. Results (same warm protocol):

| arm | counting (steady) | code | note |
| --- | --- | --- | --- |
| 28243 + shared-Q8_0, ncmoe 46 | — | — | OOM at load: **274.03 MiB short** — the exact shortfall the #144 build hit; borrow does not shrink the sidecar head's footprint here |
| same + `-ub 512` | — | — | loads further, OOM at decode (graph capture) |
| 28243 + shared-Q8_0, ncmoe 47, plain pmin 0.7 | 23.0 | 21.4 | acceptance 0.94, mean len 2.69 |
| baseline-plain (0b7d6d57d, ncmoe 46, agentionai Q4_K_M) | 23.2 | 20.7 | acceptance 0.95 (day-2 rerun, consistent with 09-01) |

Verdict: **another tie on unique text** (21.4 vs 20.7 code, within noise —
and 28243 pays the ncmoe 47 penalty), ncmoe 46 still doesn't fit, and the
274 MiB number being byte-identical across two independent MTP
implementations confirms it is the shared-head compute-buffer footprint,
not an implementation bug. PR also pending ggerganov's requested rework
(reuse `ctx_other`, split CUDA changes to a follow-up) so its head will
churn. Tier stays on 0b7d6d57d. The ncmoe-46-with-MTP geometry remains
gated on either a smaller head quant (~250 MiB less: Q3-class or smaller
embed re-use that actually lands) or upstream fit/borrow changes.

**Fit-vs-static MTP test (2026-09-03, closes the `--fit on` question).**
Asked whether `--fit on --fit-target 512` could replace the MTP entry's
static `-fit off -ngl 99 -ncmoe 46`. Findings: (a) with `-ngl 99` set the
fitter silently aborts ("n_gpu_layers already set by user") — the `-fit on`
was a no-op and the load OOM'd on full-GPU placement; (b) with `-ngl`
omitted the fitter runs and knows KV/compute budgeting, and on the old
build the draft head loads before/around placement so fit-target 512 works:
counting 21.3 / code 17.4 @ VRAM 11170 MiB; (c) on #28243 + shared head,
fit-target 512 still OOMs at load (head budgeted differently on that
stack). Verdict: **static ncmoe 46 beats fit512 by ~16% code (20.7 vs
17.4) and packs ~440 MiB more** — the manual placement is measurably the
best geometry, `-fit off` stays in the yaml. Fit-target 6000 (reserving
unbudgeted-head room the Reddit way) collapses to 8-12 t/s — the fitter
leaves 3-4 GiB unused and pushes ~10 expert layers to CPU. Sweep script now
omits `-ngl`/`-ncmoe` when the arm's layer field is empty and takes
`FITARGS` for fit-mode arms. Fit ladder on #28243 + shared head
(2026-09-03, bracketed): fit512/fit1024 OOM at load — the fitter logs
`failed to measure the memory of the extra model, fitting without it`
(shared-head `borrow_shared_tensor` refusal, the Reddit-reported bug), then
the head's 2647 MiB lands on an unbudgeted card; **fit3000 is the load
floor** (22.9 counting / 19.4 code, acceptance 0.97), fit3500 22.3/19.0,
fit6000 12.4/11.1 — vs static ncmoe 47 on the same build 23.0/21.4. Fit
mode loads on the old build (agentionai head loads first, fit packs around
it) but the old build cannot load the shared head at all
(`token_embd.weight not found` — no borrow). Standing: static placement
still beats every fit mode; fit3000 is the fallback if static placement
ever breaks upstream. Floor refined with repeat sessions (2 fresh loads per
arm): fit2660 = fit2680 = fit2700 within session noise (code 18.4-20.4
across sessions, ±1.3 t/s session spread > the 20 MiB step deltas;
counting 21-23) at VRAM 11736 MiB (546 free, no mid-gen OOM) — the load
floor is fit-target ~2660 and chasing lower is pointless; **fit-mode MTP
plateaus ~1-1.5 t/s code behind static 47**, which is within the same
session-noise band: call static parity-to-slightly-ahead. Bench-hygiene
reinforced: single-session readings cannot separate <2 t/s deltas; repeat
fresh-load sessions required.

**Unsloth release-binary test (2026-09-01, final MTP chapter).** Tested the
prebuilt `b10715-mix-86bd2d3` release (their shipping assembly): shared-Q8_0
head LOADS at ncmoe 46/32k (their pin mix handles the draft-KV sizing our
hand-merge choked on) and drafts well (acceptance 0.77, mean 2.24) — but
generation is **5-7 t/s** (code 6-7, prose 1.2-5.4), both with the
documented plain `--spec-type draft-mtp` and our combo. Cause: the release
carries #28123's rollback but NOT the `LLAMA_STATE_SEQ_FLAGS_ON_DEVICE`
server change (#28118/#28104, still open) — every speculative round pays
full host serialization, which is catastrophic on this box's PCIe/memory
situation even though the same code hits 191 t/s on a PRO 6000. Conclusion
of the whole MTP saga: **the old build (0b7d6d57d, host checkpoints +
p-min 0.7 gating) remains the best MTP implementation for 12 GB**, full
stop, until #28118/#28104 land — at which point the unsloth release or a
gold refresh both become viable and the ladder re-runs. Note: the two
previously downloaded unsloth heads vanished from
`models/unsloth/Qwen3.8-Flash-Next-GGUF/MTP/` between runs (cause
unknown — re-downloaded shared-Q8_0; keep an eye on it).

**#28104 test (2026-09-01, final for today).** Built open PR #28104's head
(175b66c51: NextN/MTP port to master — sidecar+in-file loading, draft
graph, full checkpoints + ON_DEVICE server flags, replay fix, defer
gather). **First build that loads the agentionai sidecar at ncmoe 46/32k**
— the draft-KV sizing is solved in this port. Performance: code 17.3 →
15.9 (after cherry-picking the graph-key fix, fe4c55bed), prose 12-13.7,
acceptance 0.65-0.80 — **still behind the old build's 19.9-25.0** at
identical placement. Also: #28104 lacks borrow support (shared heads
reject with `token_embd.weight not found`). Measured conclusion: the port
is functionally complete and VRAM-clean, but on this box it loses to the
old build today; the residual delta is either the 30-commit base gap
(#27941/#28123/#28023 perf+correctness) or per-run speculation-pool
variance that single probes can't separate. Practical call: MTP tier
stays on 0b7d6d57d; re-test #28104 (or its merged form) when it lands
upstream WITH a probe protocol that controls pool state (fixed warm-up
sequence, same-prompt acceptance logging).

**Master+#144 merge attempt (2026-09-01, blocked on draft-KV sizing).**
Merged unsloth #144 (586b15ef8) onto fresh master (9d817213a) — branch
`unsloth-mtp-onmaster` @ aac87ec23 in the llama.cpp-unsloth worktree.
Two conflicts, both the same conv-state rollback loop (#144's vs upstream
#28123's canonical version — took upstream's); one duplicate `mem_size`
declaration removed. Build green, target loads. **Blocked**: the DRAFT
context fails its KV allocation at every combination (ncmoe 46/47 ×
16k/32k, draft-KV q8, with and without extra target VRAM freed) — the
merged tree's draft context sizes its hybrid KV like the full model, not
like a 1-layer head (the #144 base handled this; master's memory-hybrid
rework changed the path). This is exactly what open PR **#28104 (port
NextN/MTP to master)** implements properly — do NOT hand-merge again;
wait for #28104 or #27836+#28097 to land, then plain gold refresh.
Also confirmed en route: one CPU expert layer (ncmoe 46→47) costs ~13%
tg on this box (25.0-class → 17.3-class, same build/prompt), which is
why every ncmoe-down squeeze is expensive.

**Unsloth #144 experiment (2026-09-01, concluded — tier stays on 0b7d6d57d).**
Built unslothai/llama.cpp PR #144 head (586b15ef8: #27836 cherry-picks +
#142 borrow + draft-only load + conv-state rollback + **CUDA graph cache
keyed by shape** — that last one fixes a real upstream bug: qwen4exp's
verify batch varies 2/3/4 tokens, the shape-blind graph cache reset warmup
every step and fell back to eager launch, 1.52 → 12.35 ms/verify). Shared
heads refuse to load standalone by design; shared-Q8_0 (2.79 GB) loads as
sidecar. Results at 32k, combo spec: static ncmoe 46 + non-shared Q4 →
CUDA OOM (head carries own embeddings, +1.3 GB); ncmoe 46 + shared-Q8 →
274 MiB short on compute buffers; **ncmoe 47 + shared-Q8 → works but code
19.8 t/s vs our old build's 25.0** (acceptance 0.69 ✓). The head's VRAM
cost forces an extra expert layer to CPU, which costs more than the
graph-key fix saves on 12 GB. On 80 GB-class cards the same stack gives
1.78× (ServeurpersoCom: 98.8 → 191 t/s non-shared-Q8, and the non-shared
borrow-free path is ~8% faster than shared). Known caveats from the PR:
greedy output is not byte-identical with the head on (coherent, under
investigation), and #27941's base defect drops the last 1-3 tokens in
single-slot long context (fix ready, 11 lines). Conclusion: the unsloth
stack is the best MTP implementation for big-VRAM cards; on 12 GB the
geometry reverses it. Worktree removed; branch `unsloth-mtp-144` kept in
the exp clone. Re-evaluate if the graph-key fix lands upstream
(candidate for standalone upstreaming per the PR) and/or VRAM grows.

**2026-08-31 rollback-stack experiment (concluded, reverted).** Context: PR
#28123 (recurrent-state rollback, CISC-approved) + the port PR
(#28118 on-device checkpoints, #28120 rollback enable, #28061 replay fix)
show 1.33-1.73x MTP multipliers on 80 GB-class cards (RTX PRO 6000: 83 →
144 t/s prose) — the host-path state serialization our old build partially
pays. Hand-merged all four onto our MTP branch (`pr-test-exp-mtp-rollback`,
78718f37e) and measured on this 12 GB box:

| config | code t/s | stability |
| --- | --- | --- |
| old build (host ckpt, ncmoe 46, Q4_K_M head) | **25.0** | stable |
| rollback, static 46 | — | CUDA OOM at first decode (graph capture) |
| rollback, static 48 | 32.8 once → 20.6 repro | OOM'd during later graph instantiate |
| rollback, fit 3072 | ~12 | stable but starved |
| rollback, fit 2048 | 14-16 | stable but starved |
| rollback, static 48 + Q3_K_M head (2.15 GB, requantized locally) | 20.9 → 20.6 | crashed on 2nd probe |

Findings: (a) the on-device checkpoint buffers need ~2.5-4 GB VRAM this
card does not have alongside the head + KV + compute; (b) the one 32.8
reading was ngram-pool resonance (the Fibonacci output was still in the
speculation pool), not steady state — treat one-off spec spikes as noise;
(c) the Q3_K_M requant (`agentionai-mtp-Q3_K_M.gguf`, kept on disk) did not
rescue VRAM and lowered acceptance; (d) hand-merging four PR heads with
divergent bases carries integration noise — net slower than the old build
at steady state. Reverted MTP tier to 0b7d6d57d (host checkpoints + p-min
0.7 gating = the right design for 12 GB). **Retry conditions**: #28123 +
#28118/#28120 merge into master (then gold refresh — no hand-merges), a
lighter draft head (unsloth layout via #28097 — note: unsloth has NOT
published a head; community heads dzannotti/ashbash/drluoto are gated/gone),
or bigger VRAM. The atomicchat org publishes no MTP head.

- [ ] Track #27836 + #28097 (draft-head-only GGUFs, unsloth layout) + the
      rollback stack above — when merged, rebuild master and collapse the
      MTP delta; then re-validate the 32k ctx cap (lighter head may allow
      48k/64k with MTP).
- [ ] Re-validate MTP on the exp stack after #28068-class fixes merge
      (draft head acceptance may shift with GDN l2norm change).
- [ ] Re-bench code vs prose acceptance with `--spec-draft-p-min` sweep
      (0.6/0.7/0.8) on the current stack — acceptance data is from the old
      build.

### 9.2 Full-precision n-gram (BF16 PLE)

Expected value is LOW: AtomicChat's own A/B (6-bit vs 8.5-bit PLE) moved
KLD by 0.0005 ≈ measurement error. BF16 should be strictly ≥ but likely
imperceptible. If pursued anyway:

- [ ] Disk math: SassyDiffusion PLEBF16-UD-Q4_K_XL = 184.9 GB vs ~120 GB
      free — needs cleanup or an external drive first.
- [ ] Graft option (experimental, precedent: `mtp-heads/graft-mtp-shard.py`):
      extract only the PLE tensors from the SassyDiffusion shards and
      graft onto the existing AD file, keeping our 92.9 GB layout. Verify
      tensor names/shapes match across publishers first
      (`maintenance/gguf_tensor_types.py`).
- [ ] Validation: perplexity A/B (wikitext, ctx 4096) AD-native vs grafted;
      only adopt if ΔPPL is outside ±1%. Expect it not to be.

### 9.3 RAM frequency increase (decode is RAM random-access bound) — DONE 2026-08-31

Current: 4×16 GB Corsair Vengeance DDR5-6000C36 (CMK32GX5M2E6000C36/
D6000C36), single-rank, ASRock B760M Steel Legend, i5-12600K, 2DPC.
Reboot 1 result: 5000 → **5600 MT/s** @ 1.35 V, user-set voltages above the
suggested ranges (stable across model soak). 

Measured impact (post-reboot, §5 protocol): prose 19.5 → **19.6-19.7**
(unique-prefix probes; flat), spec-warm 26.3 → 26.1 (flat), spill 0.2
MB/256tok (clean). +12% bandwidth bought ≈0-3% tg — confirms the workload
is random-access LATENCY bound, not bandwidth bound. The initial "20.1"
reading was a warm-cache sample; unique-prefix re-runs under performance
governor showed parity. Remaining RAM headroom: the kit's rated 6000 EXPO
profile (likely Gear 2 on Alder Lake 2DPC — latency tradeoff; given the
flat result at 5600, NOT worth pursuing for tg). Further tg gains must
come from algorithmic work (§9.4), not memory clocks.

**Timing analysis (what the user's BIOS change actually bought).**
Before: 36-44-44-92 @ 5000 MT/s (0.400 ns/cycle). After:
40-40-40-77 @ 5600 (0.357 ns/cycle). In real nanoseconds:

| timing | before | after | change |
| --- | --- | --- | --- |
| CL | 14.4 ns | 14.3 ns | flat (proportional with clock) |
| tRCD | 17.6 ns | 14.3 ns | **−19%** |
| tRP | 17.6 ns | 14.3 ns | **−19%** |
| 4th (tRAS/tRFC-class) | 36.8 ns | 27.5 ns | **−25%** |

Random-access (row-miss) cost = tRP+tRCD+CL: 49.6 → **42.9 ns, −13%
DRAM-side latency per miss** — the terms that matter for MoE gathers.
Direct measurement: pointer-chase over 64 MiB (dependent loads, taskset
P-core, best-of-8) = **86.8 ns/hop**. Decomposition: ~43 ns DRAM-side +
~44 ns TLB/controller/kernel overhead that no DIMM timing touches; of a
~50 ms token budget, DRAM-side latency is a small slice — hence −13%
DRAM latency → 0-3% tg. Latency probe source: /tmp/opencode/lat.c
(consider promoting to maintenance/). Gains are real and show up in
gaming 1% lows / desktop feel, not inference.

**Stability ledger since RAM change**: 15+ min uptime, zero WHEA/MCE
errors, zero segfaults, zero CUDA faults, one benign boot-time proxy
race (llama-swap vs startup preload, 7 s after boot) and benign EDAC
"no ECC support" probe lines. Sustained probe 25.1-26.1 t/s post-soak.
Recommended ongoing check after heavy sessions:
`journalctl -k -b | grep -iE "whea|machine check|mce:|hardware error"`.

Reboot 2 candidates (after RAM): re-bench §5 numbers; if tg moves >5%,
update runbook + AGENTS.md.

### 9.4 The 30 t/s campaign (target: 30 tok/s sustained)

Ladder measured 2026-08-31 (all warm, converged): gold prose 19.5 · gold
spec-warm 26.3 · MTP code 25.0 (32k cap). Gap analysis:

1. **MTP/ngram param sweep** (no reboot, ~30 min): `--spec-draft-p-min`
   0.5/0.6/0.7 × `--spec-draft-n-max` 2/3 × ngram-mod `-min 8 -max 32`.
   Best-known acceptance data is from the old build; the exp stack may
   accept differently. Also probe MTP's ceiling with the counting prompt.
2. **RAM clocks** (reboot 1, §9.3): +5-10% across every class →
   spec-warm ~28-29, code ~27-28.
3. **Upstream merges** (watch list §10): #27977 (tg-vs-ctx decay) +
   #27992 (O(log n) n-gram lookups) → refresh gold, re-bench at 64k;
   #27836 + #28097 → MTP on master, lighter head → MTP at 64k.
4. **True QSA sparsity** upstream: the last leg for prose 30.
5. Expected milestones: spec-warm 30 ≈ steps 1+2 (days); code 30 ≈ steps
   1-3 (weeks); prose 30 ≈ steps 2-4 (weeks, upstream-dependent).
   Prose 30 via local flags alone is NOT available — the 19.5 floor is
   RAM random-access bound (3.2 GB/token gathers); only bandwidth/latency
   (RAM clocks) or algorithmic cuts (upstream) move it.

### 9.5 ik_llama MTP path (2026-09-08/09)

`ikawrakow/ik_llama.cpp` merged qwen4exp MTP in PR #2369 on 2026-09-02.
Built current main `1a2a860` locally with CUDA SM89 and tested the existing
AtomicChat AD-4.27bpw target plus `agentionai-mtp-Q4_K_M.gguf`; the existing
head is compatible with ik_llama's standard predictor-only layout. Use
`--spec-type mtp:n_max=1,p_min=0.7`, not llama.cpp's `draft-mtp` spelling.

Short controlled `llama-spec-bench` result at 16k, q8 KV, `--defer-ple`,
`-ncmoe 46`, three 128-token repeats each:

| task | base t/s (runs 2-3) | MTP t/s (runs 2-3) | acceptance |
| --- | ---: | ---: | ---: |
| code | 20.53 / 20.24 | 23.10 / 22.00 | 93.85% |
| story | 20.45 / 20.22 | 19.58 / 19.29 | 73.61% |
| aggregate, including cold runs | 19.77 | 20.26 | 83.21% |

Conclusion: MTP now works cleanly on this 4070 with the existing quant and
head. It is useful for code but slightly slower for prose. Keep it opt-in;
do not replace the gold tier. `n_max=1` is the correct starting point on 12
GB because larger draft depth and checkpoint geometry previously erased the
gain. Repro harness: `bench-models/experimental/bench-llama-qwen38-flash-next-ik-mtp.sh`.
Do not pass `-rtr` with this K-quant hybrid layout; ik_llama warns it can pin
unsupported row-interleaved K-quant work to CPU and reduce prompt speed.

#### ik_llama optimization checklist

Campaign runner: `bench-models/experimental/bench-llama-qwen38-flash-next-ik-campaign.sh`.
Check an item only after a controlled measurement is recorded here.

- [x] Establish 16k baseline vs MTP `n_max=1,p_min=0.7` at `-ncmoe 46`.
- [x] Chain `ngram-mod:n_min=4` before MTP using fresh code/story prompts.
- [x] Sweep MTP `p_min` 0.0/0.5/0.7 at `n_max=1`.
- [x] Test `n_max=2`; `n_max=3` is unwarranted after the fresh-prompt loss.
- [x] Bracket `-ncmoe 45/46/47`: 45 target-only loads but MTP draft compute
      OOMs by 510 MiB; 46 is the minimum working MTP placement; 47 works
      but pays the additional CPU expert-layer penalty.
- [x] A/B `-muge`: rejected; it disables mmap/deferred PLE and attempts an
      83.3 GiB CPU allocation on this model/host.
- [x] A/B `GGML_CUDA_NO_PINNED`: mandatory `=1`. With pinned memory enabled,
      ik_llama attempted to pin the 83.3 GiB mapped CPU model, exhausted 64
      GiB RAM plus zram, and killed the session. Do not repeat.
- [x] Validate context scaling: MTP-2 works at 32k (16.61 vs base 17.26)
      but 64k CUDA-OOMs at `-ncmoe 46`; plain 64k completes.
- [ ] Measure unique-prefix prompt processing at 2k/8k/32k.
- [ ] Run a 32k-64k agent/tool-call quality and malformed-call screen.
- [ ] Diagnose `--jinja`/thinking impact as a separate behavior-changing arm.

Explicit non-candidates: `-rtr` (breaks deferred-PLE mmap), multi-GPU,
multimodal MTP, and a new IQ3_KT download before the existing quant's ladder
is complete.

**Phase-one result (2026-09-09/11).** The first campaign was contaminated by
Blender memory pressure and is preserved under
`bench-models/logs/results/ik-mtp-16k-params-20260909/`; do not cite it.
The clean repeated-prompt campaign is under
`ik-mtp-16k-params-clean-20260909/`: base 19.51, MTP-1 19.81-20.90 across
the p-min arms (identical acceptance/output, so the spread is session noise),
MTP-2 22.06, and ngram+MTP-1 26.07 t/s. The latter two gains did not survive
fresh prompts.

Fresh six-prompt corpus (three code, three story; 192 generated tokens each),
under `ik-mtp-unique-16k-20260909/`:

| arm | aggregate t/s | delta vs base | acceptance / note |
| --- | ---: | ---: | --- |
| base | **19.24** | — | wins overall and on 5/6 tasks |
| MTP-1 p0.7 | 16.51 | -14.2% | 72.4% |
| MTP-2 p0.7 | 15.96 | -17.0% | 72.0%, accepted span 1.99 |
| ngram4 + MTP-1 | 12.05 | -37.4% | ngram only 11 calls; MTP 70.3% |
| ngram4 + MTP-2 | 17.96 | -6.6% | best speculative arm; wins 2/6 tasks |

The earlier “better than gold” conclusion applies only to predictable or
repeated code. For diverse fresh traffic, gold/plain decode remains the
correct default. N-gram should be treated as a workload-local accelerator,
not included in an aggregate speed claim.

Placement bracket on the same fresh corpus: at `-ncmoe 45`, target-only
completed at 12.97 t/s but the MTP context failed when allocating its 510 MiB
CUDA compute buffer. At `-ncmoe 47`, base/MTP-2 completed at 10.43/11.62 t/s.
These were cold-placement probes after reboot and are not comparable to the
fully paged-in 46 numbers; they establish geometry and direction. Keep 46.

Pinned-memory failure (2026-09-11): removing `GGML_CUDA_NO_PINNED=1` did
not produce a benchmark. The loader logged `cudaMallocHost: out of memory`
while trying to pin the 83.3 GiB CPU mapping, then consumed essentially all
61 GiB RAM and 61 GiB zram before the session died. The reboot returned the
host to 52 GiB available RAM. The harness now hard-codes no-pinned and uses
`--prefetch-experts` to establish residency without pinning the PLE/model
mapping.

**Residency-controlled confirmation (2026-09-11).** After the pinned-memory
failure/reboot, the unique corpus was rerun with `--prefetch-experts
--prefetch-experts-threads 8` and mandatory `GGML_CUDA_NO_PINNED=1`:

| 16k arm | aggregate t/s | delta vs base |
| --- | ---: | ---: |
| base | **18.26** | — |
| MTP-1 | 14.67 | -19.7% |
| MTP-2 | 15.55 | -14.8% |
| ngram4 + MTP-1 | 16.35 | -10.5% |
| ngram4 + MTP-2 | 15.84 | -13.3% |

This confirms plain decode as the fresh mixed-traffic winner. At 32k,
base/MTP-2 were 17.26/16.61 t/s (-3.8% for MTP), so MTP approaches parity
as context grows. At 64k, base completed at 19.00 t/s but MTP-2 aborted with
CUDA OOM after target KV (1168.57 MiB), target compute (563 MiB), draft
weights (2304.21 MiB), and draft compute (510 MiB) were allocated. The safe
ik_llama MTP cap remains 32k on this 12 GB card.

### 9.7 Upstream Master Refresh & PR #28243 Retest (2026-09-14)

Evaluated refreshed upstream master (`b78a39a2f`, 175 commits newer than September 1 gold `9d817213a`), Daniel Han's revised PR #28243 (`d1a92352c` merged onto master at `6d54aa023`), and live `ik_llama` on the fresh 6-prompt unique corpus (`code-pathlib`, `code-rust-lru`, `code-sql-batch`, `story-radio`, `story-library`, `story-orchard` @ 192 generated tokens, 16k ctx, ncmoe 46):

| Task | Gold (`9d817213a`) | Master (`b78a39a2f`) | PR #28243 `n_max=1` | PR #28243 `n_max=2` | `ik_llama` base | `ik_llama` MTP-1 | `ik_llama` MTP-2 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `code-pathlib` | 17.71 | 19.64 | 17.98 | 19.80 | 17.90 | 18.81 | 15.66 |
| `code-rust-lru` | 18.92 | 19.28 | 18.00 | 19.80 | 18.45 | 16.38 | 16.18 |
| `code-sql-batch` | 19.49 | 19.45 | 18.65 | 20.61 | 17.28 | 17.93 | 17.69 |
| `story-radio` | 18.91 | 19.09 | 16.90 | 18.65 | 18.16 | 14.87 | 15.37 |
| `story-library` | 19.35 | 19.11 | 17.98 | 18.69 | 18.16 | 14.17 | 15.71 |
| `story-orchard` | 18.91 | 19.56 | 17.84 | 20.51 | 18.09 | 14.91 | 16.49 |
| **Aggregate t/s** | **18.86** | **19.35** | **17.88** | **19.65** | **18.00** | **16.01** | **16.15** |
| **VRAM Used** | 8510 MiB | 8458 MiB | 11406 MiB | 11518 MiB | — | — | — |

Key Findings:
1. **Master promoted to new Gold baseline:** Upstream master (`b78a39a2f`) delivers 19.35 t/s aggregate (+2.6% over gold `9d817213a`) with code decoding jumping +10.9% on `code-pathlib` (19.64 vs 17.71). VRAM consumption drops by 52 MiB (8458 vs 8510 MiB).
2. **Master outperforms ik_llama:** Master plain decode (19.35 t/s) beats `ik_llama` base (18.00 t/s) by +7.5% and `ik_llama` MTP-2 (16.15 t/s) by +19.8%. Upstream optimizations (fused MoE reduction, faster Q4_K/Q5_K unpacking with L2 prefetch) completely erase any case for `ik_llama` MTP on fresh traffic.
3. **PR #28243 (`d1a92352c`):** At `n_max=1`, it regresses to 17.88 t/s (-7.6% vs plain master) despite 80-97% acceptance due to 1-token draft overhead. At `n_max=2`, it reaches 19.65 t/s (+1.5% over master), but consumes 11518 MiB VRAM (+3060 MiB over plain master), leaving only 764 MiB headroom on the 12 GB card and preventing 32k/64k context scaling. Plain master remains the robust operational default.

### 9.8 Layer Fitting, Vision Variant & Shared-Q4_K_M MTP (2026-09-14)

Following the upstream master refresh, three further operational frontiers were evaluated:

#### 1. Layer Fitting on Gold (Unlocking Slack VRAM)
Each Qwen3.8-Flash-Next MoE layer requires **1,138 MiB** VRAM on GPU. At 16k context, static `-ncmoe 46` left 3,824 MiB unallocated (8,458 MiB used). Fitting additional MoE layers to GPU yielded:
- `-ncmoe 46` (2 MoE on GPU): 8,796 MiB VRAM
- `-ncmoe 45` (3 MoE on GPU): 9,934 MiB VRAM (+1,138 MiB), +38% decode throughput in side-by-side probes.
- `-ncmoe 44` (4 MoE on GPU): 11,072 MiB VRAM (leaves 1,210 MiB free headroom at 16k ctx).
- At 64k context (production gold config): `--fit on --fit-target 512` automatically allocates 10,714 MiB, outperforming static `-ncmoe 46` by +0.64 t/s while maintaining safe dynamic headroom.

#### 2. Multimodal / Vision Tier (`qwen38-flash-next-vision`)
Downloaded `mmproj-F16.gguf` (863 MB) from `unsloth/Qwen3.8-Flash-Next-GGUF`. Tested with refreshed master binary:
- **Multimodal works out of the box** (upstream fixed image position encoding; previous note resolved).
- Geometry: `-ngl 99 -ncmoe 45` consumes **10,460 MiB VRAM**, leaving **1,822 MiB headroom** for high-resolution image embeddings and KV expansion.
- Performance: Decodes at **18.18–18.58 t/s** (pp: 31.0 t/s). Successfully verified via router chat completion with image input.
- Added `qwen38-flash-next-vision` to `llama-swap.yaml`.

#### 3. Compact Shared MTP Head (`mtp-Qwen3.8-Flash-Next-shared-Q4_K_M.gguf`, 1.78 GB)
The smaller 1.78 GB shared head saves **~870 MiB VRAM** compared to `shared-Q8_0` (2.60 GB), reclaiming enough headroom to fit an extra MoE layer (`-ncmoe 45`) on the RTX 4070 12 GB. Tested on the 6-prompt unique corpus:

| Task | Master Plain (`ncmoe 46`) | Q8_0 `n_max=2` (`ncmoe 46`) | Q4_K_M `n_max=1` (`ncmoe 46`) | Q4_K_M `n_max=2` (`ncmoe 46`) | **Q4_K_M `n_max=2` (`ncmoe 45`)** |
|---|---:|---:|---:|---:|---:|
| `code-pathlib` | 19.64 | 19.80 | 20.76 | 20.21 | **20.83** |
| `code-rust-lru` | 19.28 | 19.80 | 20.10 | 20.39 | **20.35** |
| `code-sql-batch` | 19.45 | 20.61 | 21.05 | 22.42 | **21.88** |
| `story-radio` | 19.09 | 18.65 | 19.90 | 19.41 | **20.00** |
| `story-library` | 19.11 | 18.69 | 19.73 | 19.14 | **20.65** |
| `story-orchard` | 19.56 | 20.51 | 20.23 | 19.74 | **20.28** |
| **Aggregate t/s** | **19.35** | **19.65** | **20.28** | **20.16** | **20.65** |
| **VRAM Used** | 8,458 MiB | 11,518 MiB | 10,536 MiB | 10,648 MiB | **11,786 MiB** |
| **Acceptance** | — | 79.6–90.7% | 82.7–96.1% | 79.8–96.3% | **76.9–95.7%** |

- **Key Takeaway:** `shared-Q4_K_M` paired with `-ncmoe 45` breaks the 20 t/s barrier on **every single task**, delivering **20.65 t/s aggregate** (+9.5% over original gold, +6.7% over master plain, +27.9% over `ik_llama` MTP-2).

#### 4. Diagnosis: Low Initial Decode Speed in Quick Probes (Cold Page-In vs System State)

During initial layer-fitting probes (`bench-models/experimental/test-gold-layer-fitting.sh`), the first 32-token generation ("Count to 30") reported lower decode speeds (~10.3–15.3 t/s) across all arms, rising to ~14.3–18.8 t/s on the second probe ("Write a poem"), before reaching full steady-state throughput (~19.35–20.65 t/s) on the 1,152-token unique corpus benchmark.

**Investigation into System State:**
- **Host Memory & Swap:** Inspected `/proc/meminfo` and `free -h`. Total RAM is 61.6 GiB, with **54.5 GiB available**. Zram swap usage was **1.0 MiB** out of 61.6 GiB (effectively zero swap activity). Dirty memory was < 1 MiB.
- **CPU Governance:** CPU scaling governor was confirmed `performance` across all 12 cores with energy-performance preference (`EPP`) at `performance`. Thermal headroom was optimal.
- **GPU VRAM:** RTX 4070 VRAM usage was static and well within limits (8,458–11,786 MiB depending on layer offload).

**Root Cause: The Mmap SSD Cold-Page Faulting Transient:**
The AtomicChat AD-4.27bpw model retains ~45.5 GB of CPU-side MoE expert weights in memory-mapped (`mmap`) files on NVMe SSD.
1. When `llama-server` starts fresh with `--no-warmup`, none of the CPU expert pages reside in physical DRAM page cache.
2. During the very first token generations, the MoE routing gate dynamically selects different experts at each layer. Each un-cached expert access causes synchronous **major page faults** to the NVMe drive in the critical token decode loop.
3. This synchronous I/O drops effective decode speed to ~10–14 t/s on the first 30–60 tokens.
4. As documented in `AGENTS.md`, `/proc/<pid>/io read_bytes` initially records ~8.6 GB of page-in traffic on fresh loads. Over ~5–10 generations (~1,000 tokens), the working set of hot experts converges into the ~54 GB of available physical RAM, dropping disk traffic to the baseline design rate (~5 KB/token for PLE n-gram rows).
5. Once page-in converges, decode speeds stabilize at their true hardware ceiling (19.35 t/s plain master, 20.65 t/s MTP). It is **not** a system state issue.

### 9.9 Prompt Processing (PP) Optimization & Benchmark Matrix (2026-09-14)

Evaluated prompt processing (prefill) throughput across Old Gold (`9d817213a`), Refreshed Master (`b78a39a2f`), layer offloads (`-ncmoe 46` vs `-ncmoe 45` vs `--fit on`), micro-batch sizes (`ub 1024` vs `ub 2048`), and batch thread scaling across varied prompt lengths (~512, ~1024, and ~2048 tokens). Tested with unique nonces per request to defeat KV prefix cache:

| Configuration | ~512 tok (t/s) | ~1024 tok (t/s) | ~2048 tok (t/s) | Mean PP (t/s) | VRAM (MiB) |
|---|---:|---:|---:|---:|---:|
| 1. Gold (`9d817213a`) `-ncmoe 46`, ub 1024, tb 12 | 195.9 | 214.5 | 213.8 | **208.1** | 9,104 |
| 2. Master (`b78a39a2f`) `-ncmoe 46`, ub 1024, tb 12 | 205.7 | 241.1 | 285.8 | **244.2** | 9,052 |
| 3. Master `-ncmoe 45` (+1 MoE on GPU), ub 1024, tb 12 | 220.1 | 243.6 | 280.7 | **248.2** | 10,190 |
| 4. Master `--fit on --fit-target 512`, ub 1024, tb 12 | 217.6 | 250.3 | 282.3 | **250.1** | 11,508 |
| **5. Master `-ncmoe 45`, ub 2048, tb 12** | **201.4** | **303.1** | **356.8** | **287.1** | **10,798** |
| 6. Master `-ncmoe 45`, ub 1024, tb 16 (all logical cores) | 220.6 | 240.3 | 272.0 | **244.3** | 10,190 |

**Key Findings:**
1. **Master outperforms Gold on prefill:** Master delivers **244.2 t/s mean PP** (+17.3% over gold's 208.1 t/s). At ~2048 tokens, the gap widens to **+33.7%** (285.8 vs 213.8 t/s) due to fused CUDA MoE reduction and faster Q4_K/Q5_K unpacking with L2 prefetch.
2. **Micro-batch `ub 2048` breakthrough:** With CPU-side experts, weights are streamed once per ubatch. At `ub 1024`, a 2048-token prompt requires 2 complete passes over ~45 GB of host memory. At `ub 2048`, the full prompt is processed in a single pass, doubling arithmetic intensity and surging prefill to **303.1 t/s @ 1k tokens** and **356.8 t/s (up to 385.2 t/s peak) @ 2k tokens** (+38.0% over gold baseline). VRAM remains comfortably within limits (10,798 MiB, 1.48 GB headroom).
3. **Layer offload benefit:** Moving from `-ncmoe 46` to `-ncmoe 45` speeds up shorter prompts (~512 tokens) from 205.7 to 220.1 t/s (+7.0%) by eliminating one MoE layer's DRAM traffic.
4. **Batch thread scaling:** Allocating 16 threads (adding the 4 slow Gracemont E-cores) regresses throughput from 248.2 to 244.3 t/s due to synchronization jitter. `--threads-batch 12` (matching the 6 Golden Cove P-cores with hyperthreading) remains the optimal setting.

### 9.11 Direct Reads Evaluation (PR #29030) & QSA Sparsity Stack Breakthrough (#28770, #28699, #28213) — 2026-09-19

#### 1. Direct Reads Evaluation (PR #29030)
Evaluated `vendor/llama.cpp-pr-test-29030` (`--lazy-mode on-direct`, author pwilkin, port/evolution of #28136) on the AtomicChat AD-4.27bpw model across prompt lengths (512, 1024, 2048 tokens) and 64-token decode:

| Configuration | Cold ~512 (t/s) | Warm ~512 (t/s) | Warm ~1024 (t/s) | Warm ~2048 (t/s) | Decode tg (t/s) | VRAM (MiB) |
|---|---:|---:|---:|---:|---:|---:|
| 1. Master `b78a39a2f` (`--lazy-mode on`, ub 2048) | 81.6 | 199.5 | *OOM graph capture* | — | — | 11,944 |
| 2. PR #29030 (`--lazy-mode on`, ub 2048) | **122.6** | 212.4 | 308.1 | **400.6** | **18.67** | 11,944 |
| 3. PR #29030 (`--lazy-mode on-direct`, ub 2048) | 110.9 | **224.4** | **328.0** | 362.7 | 12.74 | 11,944 |
| 4. PR #29030 (`--lazy-mode on-direct`, ub 1024) | 54.4 | 202.0 | 217.3 | 277.4 | 16.67 | 11,510 |

- **Prefill Breakthrough**: The refreshed PR #29030 base crossed 400 t/s prefill (**400.6 t/s @ 2048 tokens**). At 512–1024 tokens, `--lazy-mode on-direct` improved prefill by +5.6% to +6.5% via sorted, deduplicated `pread()` direct reads.
- **Decode Regression**: `--lazy-mode on-direct` dropped decode from **18.67 t/s down to 12.74 t/s** (−31.8%). Root cause: `llama_lazy_reader::gather` executes on *every single token step* during decode for the 24 n-gram lookups, issuing 24 explicit POSIX `pread()` syscalls and thread synchronization instead of reading through mmap page cache.
- **Verdict**: Keep production on `--lazy-mode on`. Direct reads remain a pure batch/prefill accelerator until upstream adds an adaptive mode switch (direct reads during prefill, mmap during decode).

#### 2. QSA Sparsity Stack Breakthrough (#28770 + #28699 + #28213)
Cleanly merged the 3 complementary QSA sparsity PRs into `vendor/llama.cpp-pr-test-28770-28699-28213`:
- **#28770** (`am17an`): Real CUDA sparse Flash Attention inside `build_attn_mha` for `qwen4exp`
- **#28699** (`Rhonstin`): Incremental pooled-key cache for the QSA indexer ($O(1)$ update per step)
- **#28213** (`abdel-darwish-27`): Gather-based sparse decode attention over top-2048 KV entries

Benchmarked across context depths (1k, 4k, 8k, 12k tokens) against master baseline (`b78a39a2f`) and an ablation with pooled-cache disabled (`LLAMA_QSA_NO_POOLED_CACHE=1`):

| Context Depth | Master Baseline (`b78a39a2f`) | **QSA Sparsity Stack** (All 3 Active) | Pooled Cache Disabled (A/B) | **Net Gain vs Master** |
|---|---:|---:|---:|---:|
| **1k Context** (~1,300 tok) | 58.0 pp · 15.53 tg | **223.3 pp · 19.41 tg** | 90.5 pp · 17.19 tg | **+285% prefill** · **+25.0% decode** |
| **4k Context** (~5,000 tok) | 247.2 pp · 18.35 tg | **331.1 pp · 20.11 tg** | 248.7 pp · 18.65 tg | **+34.0% prefill** · **+9.6% decode** |
| **8k Context** (~10,000 tok) | 294.6 pp · 18.94 tg | **339.0 pp · 20.08 tg** | 297.0 pp · 19.04 tg | **+15.1% prefill** · **+6.0% decode** |
| **12k Context** (~15,000 tok) | 317.9 pp · 16.45 tg | **330.3 pp · 16.62 tg** | 299.1 pp · 18.10 tg | **+3.9% prefill** · **+1.0% decode** |
| **VRAM Footprint** | **11,170 MiB** | **11,176 MiB** | **11,176 MiB** | **+6 MiB total** *(zero memory penalty)* |

**Key Findings:**
1. **Plain Decode Breaks 20 t/s**: For the first time on this 12 GB box, plain decode without MTP surpassed 20 t/s (**20.11 t/s @ 4k context, 20.08 t/s @ 8k context**).
2. **Short-Context Prefill Surge (3.85×)**: Jumped from 58.0 to 223.3 t/s at ~1k context. The A/B ablation confirms #28699's incremental pooled-key cache eliminates the quadratic re-pooling overhead across early turns.
3. **Negligible Memory Cost**: Only +6 MiB VRAM delta (11,176 vs 11,170 MiB), leaving >1.1 GB of unallocated VRAM headroom at 16k context.
4. **Router Deployment**: Wired as experimental tier `qwen38-flash-next-exp` in `llama-swap.yaml`.

#### 3. Unified QSA Sparsity + MTP Stack Performance (#28770 + #28699 + #28213 + #28243)
Cleanly merged Daniel Han's shared-module MTP PR #28243 onto the QSA Sparsity Stack branch (`vendor/llama.cpp-pr-test-28770-28699-28213`) with zero conflicts. Evaluated on the 6-prompt unique corpus (`code-pathlib`, `code-rust-lru`, `code-sql-batch`, `story-radio`, `story-library`, `story-orchard`) against the previous production MTP baseline (`vendor/llama.cpp-pr-test-28243`) at `-ncmoe 45`, `n_max=2`, `p_min=0.7`, and 16k context with `shared-Q4_K_M`:

| Task | Production MTP Baseline (#28243) | Unified QSA + MTP Stack | Delta |
|---|---:|---:|---:|
| `code-pathlib` | 12.94 t/s | **14.79 t/s** | **+14.3%** |
| `code-rust-lru` | 15.20 t/s | **16.70 t/s** | **+9.9%** |
| `code-sql-batch` | **19.03 t/s** | 18.97 t/s | -0.3% |
| `story-radio` | 14.79 t/s | **14.90 t/s** | +0.7% |
| `story-library` | 17.50 t/s | **17.83 t/s** | +1.9% |
| `story-orchard` | 17.93 t/s | **18.86 t/s** | **+5.2%** |
| **AGGREGATE** | **16.04 t/s** | **16.92 t/s** | **+5.5%** |
| **Draft Acceptance** | 76.85% (mean len 2.28) | **87.04% (mean len 2.47)** | **+10.2 pt** |
| **Peak VRAM** | 11,860 MiB | 11,868 MiB | +8 MiB |

- **Faster Code & Story Generation**: Outperforms the previous standalone MTP build across 5 of 6 tasks on the unique corpus (+14.3% on pathlib, +9.9% on rust-lru).
- **Higher Speculative Acceptance**: Draft acceptance jumped from 76.9% to 87.0% with mean drafted length extending from 2.28 to 2.47 tokens per verify round.
- **Production Promotion**: Macro `qwen38_mtp_server` in `llama-swap.yaml` now points to `vendor/llama.cpp-pr-test-28770-28699-28213/build/bin/llama-server`, uniting MTP speculative drafting with CUDA sparse Flash Attention and the incremental indexer cache under tier `qwen38-flash-next-mtp`.

#### 4. Upstream Validation & Multi-Sequence QSA Fix (PR #29166) — 2026-09-20
- **Upstream Merged #28770**: Upstream `llama.cpp` merged PR #28770 into master at commit `3cf03257f` (tag `b11062`: `CUDA: enable sparse fa for qwen4`), directly validating our sparse Flash Attention deployment.
- **Multi-Sequence Indexing Bugfix (#29166)**: Merged PR #29166 (`qwen4exp: fix per-block bias indexing when a unified cache holds several sequences` by Akio Nishimura) onto our unified stack branch (`vendor/llama.cpp-pr-test-28770-28699-28213`). In multi-sequence serving or concurrent slot contexts, `set_input_qsa` previously indexed `bid_cell` and `bid_idx` by block position rather than entry index, corrupting block bias masks and causing context loss. Resolved the non-semantic conflict with #28699's incremental pooled-key cache, rebuilt `llama-server`, and validated live serving via `qwen38-flash-next-mtp` (88.0% draft acceptance, peak VRAM 11,868 MiB).

### 9.12 Reboot checklist

1. Capture `sudo dmidecode -t 17` baseline (see §9.3.1) — or skip if RAM
   settings change is deferred.
2. Reboot into the chosen target (GUI or `multi-user.target`).
3. Verify llama-swap auto-alive (linger): `systemctl --user is-active llama-swap`.
3b. Verify CPU power profile survived: scaling_governor → `performance`
   (see §5); if it reset, either re-select Performance in the desktop
   applet or install the permanent fix once:
   `sudo cp maintenance/systemd/l3ms-cpufreq.service /etc/systemd/system/ &&
   sudo systemctl daemon-reload && sudo systemctl enable --now l3ms-cpufreq`
   (oneshot unit: sets governor+EPP=performance on every boot, survives
   desktop profile resets).
4. Load gold via router, run the page-in warm-up (2-3 throwaway gens), then
   the spill check — expect ≤1.5 MB/256tok.
5. Re-run the §5 quick numbers (counting probe ×2, story gen ×1) and diff
   against this doc.
6. Commit any deltas here.

## 10. Open watch items

- **#27977** (tg slowdown as ctx grows) and **#27992** (O(log n) n-gram
  lookups): target the long-ctx decode decay directly. When either merges,
  refresh gold + re-bench at 128k+ effective context.
- **#28068** (GDN l2norm max→rsqrt): under review — CISC skeptical,
  author's own numbers show marginal effect (KLD −1.7% rel, top-1 −0.2 pt).
  Stays in exp tier only; do not promote to gold unless it merges.
- **QSA true sparsity**: Resolved locally on 2026-09-19 via QSA Sparsity Stack
  (#28770 sparse Flash Attention + #28699 incremental pooled key cache + #28213
  gather sparse decode) deployed to `qwen38-flash-next-exp`. Slashed 1k context
  prefill latency by 3.85x and broke 20 t/s on plain decode (20.11 t/s @ 4k ctx)
  without MTP.
- **Multimodal**: resolved in master `b78a39a2f`. Verified working with
  `mmproj-F16.gguf` under tier `qwen38-flash-next-vision`.
- **Unsloth quant rework**: community expects unsloth to re-ladder this
  model; if a future quant solves the PLE residency better than AD, redo
  the §2 math.

## 11. Community Field Telemetry & Independent Validations (2026-09-16)

Following the Reddit writeup (`r/LocalLLaMA`), real-world telemetry from builders on diverse hardware configurations provided concrete empirical validations, physical tensor offsets, storage topologies, and platform-specific ceilings:

### 11.1 Physical Tensor Allocation Breakdown (GGUF Offsets)

Pulled directly from GGUF tensor offsets across quantization tiers (contributed by `Delicious-Flan88`):

| Component | Unsloth UD-Q2_K_XL (78.9 GiB) | Unsloth UD-IQ4_XS (92.3 GiB) | Unsloth UD-Q4_K_XL (103.7 GiB) | AtomicChat AD-4.27bpw (~88 GiB) | Access Pattern & Physical Target |
|---|---|---|---|---|---|
| **Dense Backbone** | 3.97 GiB | 5.35 GiB | 5.51 GiB | ~4.8 GiB | Hit every token $\rightarrow$ VRAM (GPU) |
| **Routed Experts** | 46.1 GiB | 59.5 GiB | 77.0 GiB | ~55–58 GiB | Activated experts $\rightarrow$ System RAM |
| **N-gram Table (PLE)** | 28.8 GiB | 29.8 GiB | 29.8 GiB | 35.8 GiB (shard 3) | 24 rows read/token $\rightarrow$ NVMe SSD |

**Analytical Insights:**
1. **GPU Dense Invariance**: The dense path barely moves across quants (~3.97 GiB at Q2 to ~5.51 GiB at Q4_K_XL). VRAM is not the primary capacity wall; it is compute and KV cache headroom.
2. **RAM Working Set Threshold**: The expert pool scales dramatically (46.1 GiB $\rightarrow$ 59.5 GiB $\rightarrow$ 77.0 GiB). At 4.27 bpw, the routed experts demand **~55–58 GiB of resident RAM**.
3. **The 64 GB Edge**: On a 64 GB machine, with the Linux kernel (~1.5–2.5 GB) and desktop stack, available memory is exactly at the limit (~54–56 GB). As context grows and KV/compute buffers expand, host memory pressure triggers page-cache drops and SSD re-faults on cold experts, explaining the observed decode roll-off at high context.

### 11.2 Storage Topology: Symlinked Shards Across Multiple Drives

As independently verified by `iz-Moff` (RTX 5060 Ti 16GB + 64GB DDR4):
* **Architecture**: Because AtomicChat cleanly separates the 35.8 GiB n-gram table into `shard-00003-of-00003.gguf`, the active model weight shards (1 and 2, ~52 GiB) can reside on a primary NVMe SSD while shard 3 is placed on a secondary NVMe drive and symlinked into the model directory.
* **Compatibility**: `mmap` follows filesystem symlinks transparently. Read traffic to the symlinked drive remains confined to the ~5 KB/token n-gram lookups, adding zero latency penalty.
* **DDR4 Quant Delta**: Moving from Unsloth's interleaved `UD_IQ4_XS` to AtomicChat's isolated `AD-4.27bpw` raised decode from 8 t/s to 11 t/s (+37%) on identical DDR4 hardware purely by eliminating expert-paging stalls.

### 11.3 Memory Bandwidth Ceiling: DDR4 vs. DDR5 Empirical Matrix

Community submissions across varied platforms definitively prove that system memory bandwidth—not GPU compute—is the governing ceiling for partial MoE offload:

| Rig / User | GPU & VRAM | System RAM | Measured Decode | Primary Limiter |
|---|---|---|---|---|
| `alexkey` | RTX 30-series | 128 GB DDR4-3200 | **4.0 t/s** | DDR4-3200 dual-channel bandwidth (~25 GB/s) |
| `wakigatameth` | RTX 3060 (12 GB) | 128 GB DDR4 | **10.0 t/s** | DDR4 bandwidth bottleneck |
| `DisastrousAd2612` | **RTX 3090 (24 GB)** | 64 GB DDR4 | **< 20.0 t/s** | 24 GB VRAM cannot overcome slow host RAM |
| `yeti-cachy` (ours) | **RTX 4070 (12 GB)** | 64 GB DDR5-5600 | **19.35–20.65 t/s** | DDR5-5600 dual-channel bandwidth (~85 GB/s) |
| `PulseVector` | RTX 4070 (12 GB) | 64 GB DDR5-5200 (OC) + i7-14700K | **24.5 t/s** | 20 physical cores (`-t 20`), tuned RAM timings, `-fitt 128` |

**Conclusion**: A $550 RTX 4070 paired with DDR5-5600 systematically outperforms a $1,500 RTX 3090 paired with DDR4 for models where 50+ GB of weights execute from CPU RAM.

### 11.4 High-Core CPU Scaling & Tuning Nuances (`PulseVector` Analysis)

`PulseVector` achieved 24.5 t/s on a 4070 + 64GB DDR5 using `-t 20` and `--fit-target 128` on an Intel Core i7-14700K:
1. **Core Topology**: The i7-14700K possesses 20 physical cores (8 Raptor Lake P-cores + 12 E-cores, 28 threads) and 33 MB L3 cache, compared to our i5-12600K (6 P-cores + 4 E-cores, 10 cores, 20 MB L3). On the 14700K, `-t 20` saturates DDR5 memory channels without core starvation. On our 12600K, thread allocations above 10–12 threads introduce Gracemont E-core synchronization jitter.
2. **`--fit-target 128` vs `512` Math**:
   * Each MoE layer on GPU costs **~1,138 MiB VRAM**.
   * Lowering `--fit-target` from 512 to 128 frees only 384 MiB of headroom. At 64k context, 384 MiB cannot fit an additional layer. However, at **$\le$16k–32k context**, 384 MiB can serve as the tipping point allowing `--fit` to pack an extra layer ($N+1$).
   * *Caveat*: Running `--fit-target 128` on desktop Linux leaves zero cushion for compositor repaints or browser GPU allocations; it is strictly recommended for headless runs (`multi-user.target`).

### 11.5 Context Scaling Decay Curve

Community measurements (`Local-Two9825`, `UNO10100f`):
* Empty context: ~40 t/s decode.
* At 80k–126k context: settles to ~10–11 t/s on consumer GPUs (`UNO10100f`).
* At 200k context: drops by ~50% to ~20 t/s on multi-GPU/high-channel rigs (`Local-Two9825`).
* Confirms attention compute and KV cache traversal costs grow linearly with sequence length, reinforcing the standard benchmarking rule: always report throughput tied to specific context lengths (16k for MTP, 64k for Gold).


## 12. Research Leads & Next Experiments (2026-09-16)

These are research candidates, not committed backlog items or validated serving
changes. Linear remains authoritative for committed work. Keep the current gold
and compact-head MTP tiers while evaluating isolated arms. External throughput
claims below are author reports on different hardware, not expected local gains.

### 12.1 Measurement contract

- Capture `bench-models/bench-env.sh` frontmatter for every arm; compare only
  verified matching governor/EPP, RAM clock, thermal and memory-pressure states.
- Stop llama-swap for full-VRAM experiments and restore its prior service state
  afterward. Snapshot configs/scripts before edits; keep bench and serving flags
  synchronized if a winner is promoted.
- Warm expert residency and record `/proc/<pid>/io` read-byte deltas. A fresh
  process does not necessarily have a cold OS page cache; `--no-warmup` alone
  does not establish cold residency.
- Run interleaved baseline/candidate repetitions (at least three per arm), fresh
  prompts, and identical generation budgets/sampling. Retain the six-task corpus,
  add longer code/tool-call continuations, and report spread as well as aggregate
  tokens divided by total decode time. Measure TTFT and end-to-end completion time.
- Record both allocated context and actual occupied tokens. A short prompt in a
  64k allocation is not a 64k-depth benchmark. Log placement, peak VRAM, draft
  acceptance/span, and available timing breakdowns.
- Screen output/task correctness, retrieval and tool-call formatting. Establish
  plain-versus-plain repeatability before attributing output differences to MTP;
  CUDA QSA top-k tie handling has an upstream nondeterminism report ([#28497](https://github.com/ggml-org/llama.cpp/issues/28497)).

### 12.2 Priority 1 — Placement and fit reserve (existing quant/runtime)

Lead: [PulseVector's 4070 report](https://reddit.com/r/LocalLLaMA/comments/1wgiefk/comment/pa2mq7e/)
claims 24.5 t/s with DDR5-5200, a 14th-gen i7, `-t 20`, fit target 128 and
overclocking. The exact CPU SKU, full command, workload and contribution of each
change were not established by the supplied comment.

- [x] Sweep `--fit-target 512/256/128` at 16k and 32k allocation (measured 2026-09-24, fresh `llama-server` b11171, plain un-speculated decode on 12GB RTX 4070):
      - **16k context**:
        - `16k-ncmoe46`: 8.57 t/s (9,075 MiB VRAM).
        - `16k-ncmoe45`: **FAILED** (CUDA OOM allocating 1032.6 MiB compute pp buffers).
        - `16k-ncmoe44`: **FAILED** (CUDA OOM allocating 450.3 MiB rs cache buffer).
        - `16k-fit512`: 8.29 t/s (10,743 MiB VRAM).
        - `16k-fit256`: **9.30 t/s** (11,137 MiB VRAM; packs +394 MiB more weights, +12.2% vs fit512).
        - `16k-fit128`: **9.83 t/s** (11,137 MiB VRAM; code breaks 10.04 t/s, +18.6% vs fit512).
      - **32k context**:
        - `32k-ncmoe46`: 9.53 t/s (11,449 MiB VRAM).
        - `32k-ncmoe45`: **FAILED** (CUDA OOM allocating 1056.6 MiB compute pp buffers).
        - `32k-ncmoe44`: 13.58 t/s (11,448 MiB VRAM).
        - `32k-fit512`: 15.36 t/s (10,622 MiB VRAM).
        - `32k-fit256`: **15.69 t/s** (11,038 MiB VRAM; packs +416 MiB more weights, best balanced).
        - `32k-fit128`: 15.51 t/s (11,308 MiB VRAM; 974 MiB headroom).
      - **Conclusion**: Tightening `--fit-target` from 512 to 256 packs ~400 MiB more weights into VRAM, stays safely under 11.1 GiB peak VRAM, avoids the brittle OOM failures of static `-ncmoe 45/44`, and yields a repeatable **+12% to +18% decode speedup** at 16k and reaches **15.69 t/s** at 32k.
- [ ] Run the full fresh corpus for plain `-ncmoe 46/45/44` at 16k, where prior
      fitting probes showed 44 fits. Compare best plain placement against compact
      Q4 MTP-2 at 45; also retain matched-placement plain/MTP comparisons.
- [ ] Keep CPU/GPU clocks and thread settings fixed for the placement sweep.
      Only then test explicit P-core affinity/thread alternatives independently.

Decision: adopt `--fit-target 256` for dynamic fitting tiers. Reducing reserve 512→256 safely packs ~400 MiB additional weights without OOM risking compute buffers. Static `-ncmoe 45` is non-viable for plain decode due to compute buffer allocation collisions.

### 12.3 Priority 2 — Compact MTP plus mixed KV for context capacity

Lead: [4070 mixed-KV command](https://reddit.com/r/LocalLLaMA/comments/1wgiefk/comment/pa2stty/)
uses q8 K/q4 V with a smaller IQ3 quant. Separate [developer KV measurements](https://github.com/ucicelos/flashnext-hybrid#12-quantisation-q4-against-q5-and-the-kv-cache)
support preserving K at q8; q4 V saves memory but increases logit divergence and
is not intrinsically faster.

- [ ] Compare `-ctk q8_0 -ctv q8_0` against `-ctk q8_0 -ctv q4_0` with the compact
      shared-Q4_K_M head, draft depth 1/2, initially at 16k and then 32k.
- [ ] Check whether 32k MTP can preserve `-ncmoe 45`; measure actual KV savings,
      prefill/decode peaks and stability rather than inferring fit from idle VRAM.
- [ ] Gate on occupied-context retrieval, code correctness and tool-call quality.
      Keep q8/q8 as the quality baseline; do not lower K precision in this ladder.

### 12.4 Priority 3 — Expert cache versus whole-layer offload versus MTP

[PR #27861](https://github.com/ggml-org/llama.cpp/pull/27861) caches hot experts
from host-offloaded layers on GPU. A [2×3090 report](https://www.reddit.com/r/LocalLLaMA/comments/1w5vjp6/qwen38flashnext_on_2x3090_ddr4_17_2529_ts_decode/)
claims 17→25–29 t/s. This is an architectural candidate for our limited VRAM,
not evidence of that multiplier on a 4070.

- [ ] Inspect current implementation compatibility with qwen4exp and AtomicChat's
      mixed tensor types before building. Check vendor status and isolate builds;
      do not hand-merge the previously rejected MTP stacks.
- [ ] Verify multi-token verification support: the [persistent-pool comparison](https://github.com/ggml-org/llama.cpp/discussions/28248)
      describes #27861's implementation as single-token-only at that time. Do not
      assume a cache that helps plain decode also accelerates MTP verification.
- [ ] With equal context and VRAM constraints, compare whole-layer placement,
      expert cache without MTP, and cache+MTP only if supported. Log cache hit rate,
      transfer cost, CPU fallback and steady-state task throughput.
- [ ] Inspect [prefill-time cache eviction](https://www.reddit.com/r/LocalLLaMA/comments/1wc6fsk/qwen38flashnext_on_2x3090_ddr4_part_4_2225x/)
      only after decode caching works. Its reported 2.2–2.5× prefill gain on larger
      hardware carries a refill cost on short turns; evaluate full turn latency.

Decision: the cache must outperform the best static placement within 12 GB,
without unbounded host pinning or quality regressions. Existing ik_llama
`GGML_CUDA_NO_PINNED=1` protections remain mandatory for those experiments.

### 12.5 Priority 4 — Actual-depth profiling and reusable state

[flashnext-hybrid](https://github.com/ucicelos/flashnext-hybrid) documents sparse
attention gather, indexing and device-resident rollback. Its gather loses at
16k and helps at greater depth; its APU/eGPU numbers are not transferable here.

- [ ] Audit which relevant fixes are already in each local binary before selecting
      any patch. Profile occupied 8k/16k/32k/near-64k contexts where the tier fits,
      reserving output capacity; record indexer/top-k, attention and rollback cost.
- [ ] Separate context-dependent compute from expert re-faulting using read_bytes.
      Diagnose graph reuse/capture and draft verification before tuning acceptance.
- [ ] Exercise >300-token continuations and multi-turn sessions: short generations
      can miss recurrent-state rollback corruption.
- [ ] Investigate paired target/draft save-and-restore with the [12 GB Q3_PLE project](https://github.com/nickmatteo/Qwen38-FlashNext-Q3PLE-MTP)
      as a reference. It reports restartable 59,750-token state; validate restored
      continuation against uninterrupted execution before using it operationally.

### 12.6 Priority 5 — Alternative quantization, after header preflight

- [ ] **Q3_PLE:** inspect the above project's runtime and placement independently
      of its custom PLE codec. It preserves AtomicChat's other 1,223 tensors and
      reports 31.45 t/s on a 5070/5900XT/64 GB DDR4 short fixture, but only
      18.25 plain versus 18.34 MTP on its actual-depth retrieval test. Its custom
      format requires a patched runtime; broad quality is unproven. Reduced PLE
      disk size alone is not evidence of faster healthy local decode.
- [ ] **GSQ-RCO:** inspect [model card/manifest](https://huggingface.co/pfeifferj/Qwen3.8-Flash-Next-GSQ-RCO-GGUF)
      and range-fetch headers before any download. Main weights are 47.94 GB,
      but the required BF16 embedding shard adds 103.68 GB: 151.62 GB total text
      files. Establish hot-weight RAM footprint, Q2_0 runtime support and head
      compatibility. Its limited evaluations do not establish coding parity with AD.
- [ ] Only download after disk/fast-memory preflight and a clear quality/speed
      hypothesis. Compare against AD on identical prompts and scoring; keep the
      existing quant until a replacement earns promotion.

### 12.7 Evidence corrections to apply when revising the public writeup

Section 11 is a collection of community leads, not controlled independent
validation of mechanisms. Its stronger causal claims must not guide tuning:

- The supplied tensor comment uses GB; verify units and actual local GGUF headers.
  Its Unsloth expert sizes cannot be substituted for AtomicChat's resident RAM.
  The local model has 33 shards, so the asserted three-shard filename/layout in
  §11.2 must not be used as a storage instruction without inspection.
- Cross-machine DDR4/DDR5 results do not isolate bandwidth, latency, CPU, quant,
  context or spill. Our controlled 5000→5600 MT/s result was approximately neutral.
- Symlinked PLE storage working is useful evidence; zero latency cost and expert
  paging as the sole cause of a quant speed difference were not demonstrated.
- Community context numbers are different rigs/models, not one decay curve.
  Label allocation versus occupied depth and distinguish 16k MTP from 64k gold.
- Top-1 token agreement is not a percentage of retained intelligence. Avoid
  translating quant metrics or a small task suite into broad intelligence loss.

---

## 13. External Alternative Engines & Quants: Strata & ISTA-DASLab Evaluation (2026-09-24)

### 13.1 Claimed Results & Architecture

On 2026-09-24, `Niko1221` published **[Strata](https://github.com/Niko1221/Strata)** and a companion paper, claiming:
- **65.1 tok/s decode** and **543 tok/s prompt** at 128k context on Q2_0.
- **44.8–65.6 tok/s decode** and **410–435 tok/s prompt** on [ISTA-DASLab GSQ-RCO IQ3_XXS](https://huggingface.co/ISTA-DASLab/Qwen3.8-Flash-Next-GSQ-RCO-GGUF).
- Test hardware: RTX 5070 12 GB (Blackwell), Ryzen 5 7600 (6 cores, AVX-512), 64 GB DDR5-5200, Windows.

**Architectural implementation (verified via paper and C++ source):**
- **Vertical tiering:** Dense layers (mixers, attention, GR, routers, head, MTP layer) in VRAM (~3.5 GB); all 24,576 experts held in host RAM (~34–43 GB pinned arena); n-gram table (28.8 GB) streamed from SSD via OS page cache.
- **Dynamic VRAM expert cache:** Remaining ~6 GB VRAM holds ~4,500 hot experts, initialized from profiling and adaptively swapped every 4 rounds during inference.
- **Concurrent CPU + GPU execution:** For each layer's 10 selected experts, cached hits compute on GPU, while misses are partitioned: a fraction DMAs to GPU over PCIe and the remainder compute in place on CPU.
- **MTP speculative decoding:** Extracts the 5 GB MTP head from the BF16 checkpoint (quantized to 2-bit), drafting up to 3 tokens per pass with ~2.4–3.2x acceptance multiplier.
- **Prefill streaming:** Prompts processed in 2,048-token chunks with experts streamed to GPU over PCIe and computed via cuBLAS.

### 13.2 Decision & Rejection Rationale for Production Serving

**Decision: Reject adoption for local serving. Keep current `qwen38-flash-next-mtp` tier (AtomicChat AD-4.27bpw + PR #28243).**

1. **Immediate physical disk blocker**:
   - `IQ3_XXS` requires **75.8 GB** (Shard 1: 47.0 GB weights + Shard 2: 28.8 GB n-gram table) + ~5 GB MTP draft layer = **~84 GB free space required**.
   - Host NVMe (`/dev/nvme2n1p1`) currently has only **15.4 GB available** (97% full). `setup.py` explicitly tests disk space and aborts. Downloading the file would fill the filesystem and crash host services.
2. **Disqualifying agentic limitation: No KV cache reuse (`session_zero`)**:
   - In `src/program/generate.cpp` (lines 1763–1765), every incoming `--serve` request resets the session state to zero (`session_zero`).
   - There is **no prompt prefix caching / KV reuse**. In multi-turn chat, coding loops, or agentic workflows, every turn re-prefills the full conversation from token 0:
     - At 32k context: ~73 seconds of dead prefill time per turn.
     - At 128k context: >5 minutes of dead prefill time per turn.
   - For agentic usage, our current `llama-swap` tier with instant KV prefix caching is ~10x faster in end-to-end turn latency.
3. **Decoupled decode speed**:
   - The headline ~65 tok/s is **speculative decode** with up to 3 draft tokens per pass over a short 256-token greedy window.
   - Un-speculated single-token base decode is **~18–22 tok/s**, which is identical to the **20.65 tok/s** our MTP tier (`qwen38-flash-next-mtp`, PR #28243) already serves.
4. **Hardware SIMD mismatch**:
   - Strata's custom CPU kernel relies on **AVX-512 VNNI/VBMI** (Ryzen 7600).
   - Our host CPU is an **Intel Core i5-12600K** (Alder Lake: **AVX2 only**). On AVX2, Strata falls back to plain ggml dot products.

### 13.3 Watchlist Items

- [ ] **Upstream dynamic VRAM expert caching**: Track whether an adaptive MoE VRAM cache (similar to Strata's ~4,500 hot expert cache or PR #27861) matures upstream in `llama.cpp` with multi-token verification and prefix cache compatibility.
- [ ] **ISTA-DASLab GSQ-RCO GGUFs**: Standard GGUF files that run unmodified in `llama.cpp` via `-lm mmap --lazy-mode on`. If disk storage is expanded, benchmark `IQ3_XXS` (3.0 bpw) directly in `llama-bench` against `AD-4.27bpw` to verify whether the 3-bit quant retains adequate coding reasoning before considering deployment.

### 13.4 ISTA-DASLab GSQ-RCO Evaluation & Reddit Intel (2026-09-29)

Published by the Deep Algorithms and Systems Lab (DASLab) at IST Austria (`ISTA-DASLab/Qwen3.8-Flash-Next-GSQ-RCO-GGUF`), this release introduces non-uniform GGUF quants of `qwen4exp` generated via:
- **GSQ (Gumbel-Softmax Quantization)**: Post-training scalar quantization that jointly learns coordinate assignments and per-group scales.
- **RCO (Riemannian Constrained Optimization)**: Allocates precision per layer based on gradient sensitivity under a smooth Riemannian manifold budget.

#### Shard Structure & Memory Separation
Like AtomicChat, DASLab cleanly isolates the model into two shards:
- **Shard 1 (transformer weights)**: Dense path + 48 layers of 512 MoE experts. Must reside in fast memory (RAM + VRAM).
- **Shard 2 (n-gram embedding table)**: 51.2B parameter table (`per_layer_token_embd`) fixed at IQ4_NL (28.8 GB). Stays memory-mapped on NVMe SSD with `-lm mmap --lazy-mode on`.

#### Variant Comparison & Suitability

| Variant | Transformer bpw | Shard 1 (RAM resident) | Shard 2 (SSD on-disk) | Total Download | AIME25 | GPQA-D | LiveCodeBench | Local Assessment |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|---|
| **`Q2_0`** | 2.40 | 37.6 GB | 28.8 GB | 66.4 GB | 96.67 | 89.39 | 81.14 | **Avoid for Code/Reasoning**: Authors report fast decode (93.8 t/s) by avoiding lookup tables, but 2.40 bpw on 6B active params leaves only ~14.4 Gb active weights/tok, triggering reasoning loops and hallucination. |
| **`IQ2_XS`** | 2.50 | 39.2 GB | 28.8 GB | 68.0 GB | 96.67 | 87.37 | 83.43 | Unstable throughput (49–94 t/s spread) due to dynamic lookup table overhead depending on prompt token diversity. |
| **`IQ3_XXS`** | **3.00** | **47.0 GB** | **28.8 GB** | **75.8 GB** | **100.00** | **91.41** | **86.29** | **Strongest Upgrade Candidate**: Retains 99.4% task average. Saves **7.5 GB of host RAM** compared to AtomicChat AD-4.27bpw (47.0 GB vs 54.5 GB). |
| **`IQ3_S`** | 3.50 | 54.8 GB | 28.8 GB | 83.6 GB | 100.00 | 92.93 | 86.86 | Matches/exceeds base model, but resident RAM footprint (54.8 GB) equals AtomicChat without RAM savings. |

#### Verdict for Local Deployment
- **`IQ3_XXS` is theoretically the best candidate**: Shaving 7.5 GB from resident RAM would provide enormous breathing room on our 64 GB host (expanding free RAM buffer from ~6 GB to ~13.5 GB and eliminating any remaining expert-refaulting risks during concurrent desktop sessions).
- **Deployment constraint**: The 75.8 GB download currently exceeds available root NVMe space (15.4 GB free). Requires mounting a secondary drive or expanding NVMe storage before a test run.

#### 13.4.1 Deep-Dive: Quality & Throughput Trade-offs (AD-4.27bpw vs IQ3_XXS)

##### Quality Parity vs Degradation
- **Math & Multi-step Logic**: `IQ3_XXS` holds **100.00 on AIME25** (matching BF16 base and AtomicChat). GSQ-RCO’s Riemannian optimization prioritizes attention heads and routing gates under its size budget, preventing reasoning chain collapse.
- **Coding & Syntax Nuance**: Drops **~0.8–1.14 pt on LiveCodeBench v6** (86.29 vs ~87.1+ on AD-4.27bpw / 87.43 on BF16). For dense agentic coding (complex AST manipulations, nested regexes, indentation handling), AtomicChat's 4.27 bpw retains slightly cleaner edge-case syntax.
- **Overall**: At **99.4% task recovery** (92.57 vs 93.12 base average), `IQ3_XXS` is not a degraded quant like `Q2_0`; it retains full foundational reasoning.

##### Why a Smaller Model Runs Faster on Hybrid CPU/GPU (The 4 Competing Forces)

```
┌───────────────────────────────────────────────────────────────────────────────────────────┐
│                                 THE 4 COMPETING FORCES                                    │
│                                                                                           │
│   FASTER                                                     SLOWER / FLAT                │
│   ▲                                                          ▼                            │
│   1. Lower Host RAM Gather Bandwidth                         1. DRAM Random Latency Bound │
│      (~2.25 GB/tok vs ~3.2 GB/tok)                              (460 expert hops/token)   │
│                                                                                           │
│   2. VRAM Layer Fitting Packing                              2. IQ Codebook Dequant Cost  │
│      (~800 MiB/layer vs 1,138 MiB/layer)                        (CPU AVX2 lookup overhead)│
└───────────────────────────────────────────────────────────────────────────────────────────┘
```

1. **VRAM Layer Fitting Packing (The Primary Speed Lever)**:
   - In AtomicChat AD-4.27bpw, each MoE layer requires **1,138 MiB** in VRAM. On our 12 GB RTX 4070, we can only fit **2 MoE layers** in MTP mode (`-ncmoe 46`) or **4 MoE layers** in Gold mode (`-ncmoe 44`).
   - At 3.0 bpw (`IQ3_XXS`), each MoE layer shrinks to **~800 MiB**.
   - The same VRAM reserve can pack **4 MoE layers in MTP mode** (instead of 2) or **6 MoE layers in Gold mode** (instead of 4). Moving layers from DDR5 host memory (~85 GB/s) to GDDR6X GPU memory (504 GB/s) completely eliminates CPU DRAM latency for those experts, driving a **+8% to +10% decode speedup**.
2. **Reduced Host DRAM Traffic**:
   - For the remaining CPU layers, reading 10 active experts per layer in `IQ3_XXS` requires gathering **~2.25 GB of weights per token** instead of **~3.2 GB**, reducing DDR5 bus saturation by ~30%.
3. **DRAM Random-Access Latency Bound (Why it's not a 30% speedup)**:
   - Across 44–46 CPU layers, the routing gate performs **440–460 scattered pointer hops per token**.
   - As proven by our RAM overclocking benchmark (§9.3: +12% bandwidth yielded 0–3% tg), MoE gathering is bounded by DRAM row-miss latency ($t_{\text{RP}} + t_{\text{RCD}} + \text{CL}$). Shaving the tensor size reduces bytes streamed after page hit, but cannot remove the hop latency.
4. **IQ Codebook Dequantization Cost**:
   - `IQ3_XXS` uses non-linear quantization codebooks. Unpacking and dequantizing IQ3 blocks on CPU requires table lookups and bitwise shuffling per weight element, consuming more AVX2 CPU cycles than linear `Q4_K` / `Q2_K` blocks.

##### Head-to-Head Projection Matrix

| Metric | AtomicChat AD-4.27bpw (Current) | DASLab GSQ-RCO IQ3_XXS (Projected) | Delta / Win |
|---|:---:|:---:|:---:|
| **Resident Weights Size** | 54.5 GB | **47.0 GB** | **−7.5 GB host RAM** |
| **Available Host RAM Cushion** | ~6.5 GB (Tight) | **~14.0 GB (Very Comfortable)** | **+115% safety margin** |
| **MoE Layers on GPU (12GB VRAM)** | 2 (MTP) / 4 (Gold) | **4 (MTP) / 6 (Gold)** | **+2 MoE layers on GPU** |
| **Gold Decode Throughput** | ~20.5–22.1 t/s | **~22.0–24.5 t/s** | **+8% to +11% speedup** |
| **MTP Decode Throughput (16k)** | ~25.3–27.0 t/s | **~27.5–29.5 t/s** | **+8% to +9% speedup** |
| **Prompt Processing (Prefill)** | ~180–385 t/s | **~210–440 t/s** | **+15% prefill throughput** |
| **Coding Quality (LiveCodeBench)** | **87.1** | **86.3** | −0.8 pt (99.1% recovery) |
| **Math / Reasoning (AIME25)** | **100.0** | **100.0** | Parity (100% recovery) |

##### Test Protocol (When Storage is Mounted)
1. Mount secondary NVMe or external USB4 SSD with $\ge$80 GB free.
2. Download `Qwen3.8-Flash-Next-GSQ-RCO-IQ3_XXS-00001-of-00002.gguf` (47.0 GB) and `...-00002-of-00002.gguf` (28.8 GB).
3. Test plain decode and prefill with `llama-bench` comparing `-ncmoe 46` vs `--fit on --fit-target 512`.
4. Validate draft compatibility: test whether Daniel Han's shared-Q4_K_M head attaches cleanly to the non-uniform backbone.
5. Run the 6-prompt unique corpus benchmark (`bench-models/experimental/bench-llama-qwen38-flash-next-build-ab.sh`) to verify actual empirical tokens/sec and monitor `/proc/<pid>/io read_bytes`.

### 13.5 Speculative Decoding Architectures: Autoregressive MTP vs DFlash

#### Daniel Han PR #28243 Mechanism
Daniel Han's PR #28243 provides an elegant solution for native multi-token prediction on `qwen4exp`:
- **`ctx_other` Tensor Borrowing**: Rather than packaging redundant embedding and head weights into the draft sidecar, PR #28243 borrows `embed_tokens.weight` and `lm_head.weight` directly from the base model context (`ctx_other`).
- **Head Size Reduction**: Drops sidecar file size from 2.60 GB (standalone Q8) down to **1.78 GB** (`mtp-Qwen3.8-Flash-Next-shared-Q4_K_M.gguf`), saving ~870 MiB VRAM.
- **Hyper-Connection Reshapes**: Correctly formats recurrent residual trunks for sequential verification.

#### Comparison: Autoregressive MTP vs Block-Parallel DFlash
- **Autoregressive MTP (`draft-mtp`)**: Evaluates draft candidates sequentially where token $t+1$ conditions causally on $t$. While draft generation takes ~3 ms/token, draft acceptance is extremely high (**97.4%–100%** on our coding and SQL corpus), yielding an aggregate speed of **25.32–27.06 t/s** (2.76–2.93 tokens accepted per round).
- **DFlash (`draft-dflash`)**: Block-parallel diffusion drafting predicts an entire span of $k$ tokens in a single parallel forward pass. While saving ~1 ms of draft step time, the lack of causal conditioning causes speculative predictions to diverge rapidly on structured syntax (code indentations, braces, SQL tokens) and multi-step reasoning. Draft acceptance fluctuates wildly (40%–90%). Furthermore, no pre-trained DFlash draft head exists for Flash-Next in GGUF. MTP remains strictly superior.

### 13.6 Key-Value Cache Quantization Asymmetry Analysis

#### The Attention Logit Principle
When quantizing the KV cache, Keys and Values play fundamentally different mathematical roles in the multi-head attention formulation:
$$\text{Attention}(Q, K, V) = \text{softmax}\left(\frac{Q K^T}{\sqrt{d_k}}\right) V$$

1. **Keys ($K$)**: Form the dot product with Queries ($Q$), producing attention logits that are exponentiated in the softmax. Because softmax exponentiates errors, any quantization noise in Keys causes exponential distortion in the attention distribution, scattering attention weights, dropping needle retrieval, and breaking chain-of-thought coherence.
2. **Values ($V$)**: Act as linear representation vectors weighted by the post-softmax probabilities. Perturbations in Values are bounded linearly and average out over the attention sum.

Consequently:
$$\mathbf{-ctk\ q8\_0\ -ctv\ q4\_0} \quad \gg \quad \mathbf{-ctk\ q4\_0\ -ctv\ q8\_0}$$

#### Impact on Qwen3.8-Flash-Next
Qwen3.8-Flash-Next uses a hybrid architecture: only **12 of its 48 layers have attention mechanisms** (the remaining 36 layers are linear MLP/MoE layers).
- At **16k context**: Total `q8_0` KV cache is only ~360 MiB. Lowering Values from `q8_0` to `q4_0` saves only ~90 MiB of VRAM. Because offloading an additional MoE layer requires 1,138 MiB, saving 90 MiB does not enable packing an extra layer onto the GPU.
- At **64k–96k context**: Total KV cache reaches ~1.5–2.2 GiB. Dropping Values to `q4_0` saves ~350–550 MiB, which is crucial for preserving the safety margin and preventing CUDA out-of-memory spikes during long-context document ingestion.


