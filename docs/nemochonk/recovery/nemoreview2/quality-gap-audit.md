> Sanitized archive of `.local/nemochonk-recovery/nemoreview2/quality-gap-audit.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 9 quality-gap root-cause audit — strata-nemochonk 91.61% vs chonk.cpp 97.994% top-1

Seat: `nemoreview2` · Task: `task-029` · Audit performed 2026-12-19 on 2026-12-18 evidence
Repo: `<L3MS_ROOT>` · Mode: **read-only, CPU-only static source audit** (no GPU job, model launch, benchmark, build, service change, commit, push, or source edit was performed; no repository file was modified).

**Path legend:** `S/` = `vendor/strata-nemochonk-ab/src-pre/engine/src/nemochonk/` · `C/` = `vendor/llama.cpp-chonk/` (HEAD `e5d71b5` + the six patches applied as an uncommitted working-tree diff) · `R/` = `vendor/llama.cpp-master-next/` (HEAD `e5d71b5`, the reference binary's source; `tools/perplexity/perplexity.cpp` is byte-identical between `C/` and `R/`).

**Evidence integrity:** the current `S/` tree hashes match the run-era records in `logs/results/nemochonk-kld-20261218-omni4pre8/harness.txt` (`nc_engine.cu` `db07627b331fcabc`, `nc_main.cpp` `dfab04eec0f80a25`, `nc_cpu_mxfp4_avx2.cpp` `34aa3272a02ae612`), so file:line citations below describe the source of the binary that produced the 91.61% row. All line numbers were re-verified with `grep -n` during this audit.

---

## 1. Measured facts (quoted from committed logs; not re-measured here)

| Arm | Metric | Result | Source |
|---|---|---|---|
| Reference (llama.cpp `master-next` `e5d71b589`, f16 KV, `--cpu-moe`) | base logits | `ref-nemo-f16.kld`, 8 chunks × 1024 tokens, batch 1024, positions 512..1022 scored per chunk (511 × 8 = 4088) | `logs/results/nemochonk-kld-20261218-omni4pre8/ref-llama-f16.log`, `README.md` |
| Reference rerun (noise floor) | top-1 / KLD vs own base | 100.0% / −0.0000 | `omni4pre8/README.md` |
| **Strata native (`omni4pre8`)** | top-1 agree vs reference | **91.609589%** (3745/4088), top-1-only, unpaired, **no candidate KLD** | `omni4pre8/kld.jsonl` |
| **chonk.cpp run4** (q8_0 KV, `LLAMA_NEMOCHONK_GDP3=compact`) | Same top p / mean KLD vs **same** reference file | **97.994 ± 0.219% / 0.003345 ± 0.000480** | `logs/results/nemochonk-20261218/chonk-ab/run4/chonk-kld-8chunk.log`, `task-output.txt:67` |

Gap: **6.38 pp on identical token ids against the identical reference logits.**

Metric comparability was verified statically: llama.cpp's "Same top p" counts positions where the candidate argmax equals the base argmax (`R/tools/perplexity/perplexity.cpp:238-239`, `imax == imax_base`), which is the same quantity as the grader's `top1_agree`. Row alignment was verified end-to-end: reference rows are positions `first = n_ctx/2 = 512 .. n_ctx-2 = 1022` (`R/tools/perplexity/perplexity.cpp:540,573,608`; `bench-models/qwen4-strata-kld.py:28-29`), Strata emits rows `first..n_sid-2` (`S/nc_main.cpp:829-841`), and the grader maps `j = p0 + k − first` (`qwen4-strata-kld.py:206`). **No off-by-one exists.** State-reset semantics match: the reference clears memory per chunk (`R/tools/perplexity/perplexity.cpp:551,1787`) and the harness runs one fresh Strata process per chunk plus `eng.reset_state()` (`bench-models/nemochonk-kld.sh:505-512`; `S/nc_main.cpp:822`).

Per-chunk top-1 (recomputed read-only from `omni4pre8/kld.jsonl` `positions_top1`; chonk per-chunk derived from its cumulative log rows, which were verified cumulative — row 8 equals the final printed mean):

| chunk | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---|---|---|---|---|---|---|---|
| Strata % | 97.26 | 88.45 | 88.45 | 96.28 | 88.06 | 88.06 | 97.46 | 88.85 |
| chonk % (derived) | 99.41 | 96.87 | 96.87 | 99.22 | 96.87 | 98.05 | 99.02 | 97.65 |
| deficit pp | 2.15 | 8.42 | 8.42 | 2.94 | 8.81 | 9.99 | 1.56 | 8.80 |

Chunks 0, 3, 6 are the top-3 chunks **for both engines** — the pattern is intrinsic to the text's top-1 margin distribution, not a Strata state-carry artifact. Within-chunk error profiles are flat (e.g. chunk 0 error by position quartile: 0.0 / 4.7 / 4.7 / 1.6%; chunk 1: 12.5 / 13.3 / 10.9 / 9.4%), so the cause acts at chunk level, not as within-chunk decode-step accumulation. Strata's deficit is 1.6–2.9 pp on the high-margin chunks and 8.4–10.0 pp on the low-margin chunks — the signature of **added logit noise flipping near-ties where margins are small**, not of a constant bias or a boundary mechanism.

---

## 2. Hypotheses eliminated (with evidence)

1. **Lightning-indexer / sparse top-k key precision (the dispatch's Patch-01 hypothesis).** The GGUF carries `nemochonk.attention.indexer.top_k = 2048` (read-only header parse). Both engines activate the indexer only when `pos > top_k` (`S/nc_engine.cu:2621`; `C/src/models/nemochonk.cpp:381-384`). The gate scores positions ≤ 1023 inside 1024-token chunks, so **the indexer and top-k selection never execute in this measurement** — DSA layers run full attention throughout. Patch-01-style key staging, Strata's bf16 indexer keys, and top-k tie-breaking (findings C1–C4 in §5) **cannot explain any of the 6.38 pp**. They matter for >2048-token serving only.
2. **KV cache type.** Error vs the f16 reference orders as f16 (≤2⁻¹¹) < **bf16 (≤2⁻⁹, Strata)** < q8_0 (~0.4% of block amax, chonk gate). chonk scored 97.994% with the *more* lossy KV; Strata's bf16 KV is closer to the reference. KV type predicts the opposite of the observed gap and is exonerated. (Strata's K/V do inherit bf16 rounding of the projection *input* — that is an activation-precision issue, counted in RC-1, not a KV-storage issue.)
3. **MXFP4 weight dequantization.** Bit-exact on both sides: identical E2M1 value LUT (`S/nc_cpu_mxfp4_avx2.cpp:133-135` vs `C/ggml/src/ggml-common.h:1162-1165`), identical E8M0 decode with the 0.5 folded into the scale (`S/nc_cpu_mxfp4_avx2.cpp:52-57,142` vs `C/ggml/src/ggml-impl.h:530-552`), identical 17-byte block layout and nibble order (`C/ggml/src/ggml-common.h:237-242`; `S/nc_cpu_mxfp4.cpp:172-186`), and Strata's raw→OCP GPU conversion `k_convert_mxfp4_raw_to_ocp` (`S/nc_kernels.cu:4620-4660`) is a pure byte permutation with the scale copied verbatim. The E8M0 e=0/e=255 special cases do diverge (Strata skips e=0 / maps e=255→Inf; ggml uses 2⁻¹²⁷/2¹²⁷), but a read-only sample of ~1.23M blocks found e∈[64,122] only — latent, not exercised.
4. **`--use_fast_math`.** Both codebases compile all CUDA with it (`S/../CMakeLists.txt:131`; `C/ggml/src/ggml-cuda/CMakeLists.txt:195`), and the reference binary shares the same ggml-cuda lineage. Parity, not a differentiator.
5. **GDP3 recurrence structure.** State dtype (fp32 both), rectangular [S_k=128, S_v=64] state (both), R=3 Householder updates per token, decay applied once per real token before update 0, read after update R−1, fp32 fmaf accumulation, q/k L2-norm formula (eps 1e-6), softplus/sigmoid formulas, conv weight order, zero left-padding — all at parity (`S/nc_kernels.cu:1487-1685` vs `C/ggml/src/ggml-cuda/gated_delta_net.cu:707-796`; graph wiring `C/src/models/nemochonk.cpp:399-487`). The recurrence *math* is not the problem; the *activation dtypes feeding it* are (RC-1).
6. **Row/position alignment and state reset.** Verified aligned (§1). An off-by-one would crater agreement to near zero, not 91.61%.
7. **Argmax tie-breaking.** Strata's GPU argmax already breaks ties to the lowest index (`S/nc_kernels.cu:4218,4229,4246`), matching chonk Patch 02 (`C/ggml/src/ggml-cuda/argmax.cu:32,61`); only the leading-NaN→+INF mapping is absent (`S/nc_kernels.cu:4213` vs `C/argmax.cu:21`) — latent unless logits[0] is NaN.

---

## 3. Root cause ranking

### RC-1 (dominant): systematic bf16 activation rounding at every sublayer boundary in Strata vs F32 activations in chonk/reference

chonk runs the entire NemoChonk graph with **F32 activations** (projections via `build_lora_mm` → `ggml_mul_mat` F32 output `C/src/models/nemochonk.cpp:414-426`, F32 proof `C/ggml/src/ggml.c:1689,3471`; F32 conv `C/ggml/src/ggml-cuda/ssm-conv.cu:207`; F32 gate/norm/output `C/src/models/nemochonk.cpp:484-487`; F32 residuals). Strata's native engine rounds activations to **bf16 at every stage boundary**:

- **Residual stream boundary (largest single systematic term):** the stream itself is fp32 (`S/nc_engine.cu:391,4213`), but every sublayer read/write rounds through bf16 — `nc_wide_read_rmsnorm(..., __nv_bfloat16* out, ...)` and `nc_wide_write(float* streams, const __nv_bfloat16* update, ...)` (`S/nc_kernels.cuh:41-46`).
- **All projections:** `nc_linear` is bf16-in/bf16-out (`S/nc_kernels.cu:1201-1206`; cublasGemmEx `CUDA_R_16BF` with `CUBLAS_COMPUTE_32F` `:914,936-950`). An fp32-output variant exists (`nc_linear_f32` `:1299`) but is used only for router logits and lm_head (`S/nc_engine.cu:2820,5576-5734`).
- **GDP mixer (32 layers):** q/k/v projections output bf16 → conv in/out bf16 (`S/nc_kernels.cu:1457-1458`) → recurrence reads bf16 q/k/v (`:1488-1492,1591-1595`); `decay_raw`/`beta_raw` are bf16-rounded **before** softplus/sigmoid, and the resulting decay error compounds multiplicatively in the fp32 state every token (`:1522-1526,1617-1619`); recurrence output rounded to bf16 before gate/norm (`:1572,1654,1866`); conv weights rounded to bf16 at load (`S/nc_engine.cu:2218`). chonk feeds the compact kernel F32 q/k/v/g/beta end-to-end (`C/src/models/nemochonk.cpp:414-456`; kernel `T=float` dispatch `C/ggml/src/ggml-cuda/gated_delta_net.cu:877-886`).
- **DSA mixer (8 layers):** all activation buffers bf16 (`S/nc_engine.cu:415-423`); attention output rounded to bf16 before `wo` on **every** path (`S/nc_kernels.cu:2699-2703,2821,2973-2976`) vs chonk's F32 fattn output into `build_lora_mm` (`C/src/models/nemochonk.cpp:321`); prefill indexer scores use BF16 tensor cores vs chonk's fp32 fmaf (latent here — indexer inactive, §2.1).
- **MoE (28 layers):** expert latent rounded to bf16 (`S/nc_engine.cu:2823-2825`); the w1→w2 inter-activation is rounded to bf16 **twice** inside clamped-relu² (`S/nc_cpu_mxfp4.cpp:84-101`, applied `:1283-1285`); GPU decode path takes bf16 activations straight into the dot (`S/nc_kernels.cu:3274-3306`).

**Mechanism:** each bf16 rounding injects up to 2⁻⁹ (~0.2%) relative error; with ~40 layers × several boundaries per layer, the perturbations integrate through the fp32 recurrent state and residual stream. chonk (F32 activations, only weights quantized + q8_0 KV) has no comparable term, which is the structural reason it sits at 98% while Strata sits at 91.6%.

**Impact estimate (static):** dominant; plausibly the majority of the 6.38 pp. The measured deficit pattern — 1.6–2.9 pp on high-margin chunks vs 8.4–10.0 pp on low-margin chunks (§1) — is exactly what added logit noise produces when it flips near-ties: little damage where the reference's top-2 margin is large, heavy damage where it is small. A constant systematic bias would hit all chunks equally; a boundary bug would spike at chunk edges. Neither is observed.

**Minimal fix plan:** introduce F32 activation paths one boundary at a time and A/B each with the existing gate: (1) GDP q/k/v through `nc_linear_f32` + F32 conv + `const float*` recurrence inputs; (2) F32 `decay_raw`/`beta_raw` with softplus/sigmoid in fp32 elementwise kernels (mirror `C/src/models/nemochonk.cpp:427-431`); (3) F32 recurrence/attention outputs into gate/norm/`wo`; (4) F32 wide-stream read/write. Each step is small and individually measurable; do not bundle.

### RC-2: scorer execution-shape mismatch — BOS context on chunks 1–7, and decode-mode scoring vs a prefill-mode reference

**(a) BOS context mismatch (verified statically + by file sampling).** The model's tokenizer is `tekken-num3` (GGUF `tokenizer.ggml.pre`), which sets `add_bos = true` (`R/src/llama-vocab.cpp:2688-2693`; `bos_token_id = 1`). The reference **replaces each chunk's position-0 token with BOS before evaluation** — in both the base-write path (`R/tools/perplexity/perplexity.cpp:564-579`, substitution before `batch.add`) and the compare path (`:1800-1815`) — while the base file stores the **original** ids (`:522-524`, written before the loop). The harness extracts those original ids into `chunk*.tok` (`qwen4-strata-kld.py:181-186`) and Strata's scorer feeds them **verbatim** — BOS injection exists only in Strata's text-prompt paths (`S/nc_main.cpp:887,981`; `S/nc_tekken.hpp:526,598`), never in the `--score-tokens` path (`S/nc_main.cpp:768-843`). File sampling: `chunk0.tok` starts with id **1** (BOS, prepended at corpus start — chunk 0 is aligned); chunks 1–7 start with 17878, 3286, 1097, 4137, 13424, 5227, 1046 — **all 511 scored positions in 7 of 8 chunks were computed under a different position-0 token than the reference.**

*Impact bound (from the measured per-chunk deficits):* BOS misalignment does **not** correlate with the deficit pattern — chunks 3 and 6 are misaligned yet sit in the low-deficit group (2.94 / 1.56 pp), and chunk 0 is aligned yet still shows a 2.15 pp deficit. BOS is therefore bounded to roughly ≤1 pp of the gap; it is a real comparability defect, not the dominant cause.

*Minimal fix:* one line in the scorer — set `sids[0] = TekkenTokenizer::ID_BOS` before the prefill at `S/nc_main.cpp:824` (mirrors `R/tools/perplexity/perplexity.cpp:1803-1804`; no-op for chunk 0).

**(b) Decode-mode scoring vs prefill-mode reference.** 510 of 511 Strata rows per chunk are produced by sequential **1-token decode steps** after a 513-token prefill (`S/nc_main.cpp:824-841`); the prefill itself splits into engine chunks [256, 256, 1] (`S/nc_engine.cu:5345-5346`; log `chunk=256`), putting the trailing 1-token chunk on the decode path too. The decode path differs numerically from prefill inside Strata: `dec_q8` activation quantization for k-quant linears (`S/nc_engine.cu:5414`), CUDA graphs, device-routed **GPU resident experts with bf16 activations and atomicAdd accumulation** (`S/nc_engine.cu:827-830`; `S/nc_kernels.cu:3338,3533`) while T=256 prefill chunks run **all experts on CPU AVX2** (`S/nc_engine.cu:4569-4614`; log "cold-expert GPU prefill OFF (CPU AVX2)"), split-K vs tensor-core attention (`S/nc_kernels.cu:2995-3040`), and WY-fp32-SGEMM prefill recurrence vs sequential-fmaf decode recurrence (`S/nc_kernels.cu:1898` vs `:1617-1640`). The reference scores **every** row in batched prefill mode (batch 1024, `ref-llama-f16.log`; chonk gate batch 512, `chonk-kld-8chunk.log:5`). Even Strata's own prefill and decode paths disagree with each other, so 510/511 candidate rows come from a numerically different execution mode than every reference row.

*Minimal fix:* add a prefill-mode scoring path — one `forward_tokens(1024)` per chunk with a per-position argmax/logits dump for positions 512..1022 (only the last position's logits are produced today, `S/nc_engine.cu:5549-5588`; `--chunk 1024` alone is insufficient). This also removes the decode-only extras (atomicAdd non-determinism, device-routed bf16 GPU experts) from the measurement.

### RC-3: expert compute structure — int8 activation dots (reference/chonk) vs bf16/fp32 FMA (Strata), plus non-deterministic GPU accumulation

Weights decode bit-exactly everywhere (§2.3); the divergence is activation-side. The reference (and chonk, if its gate ran `--cpu-moe` — **not recorded in the run4 logs, attribution conditional**) quantizes activations to int8 per 32-block and computes **integer dots** (`C/ggml/src/ggml-cpu/ggml-cpu.c:290-294` `.vec_dot_type = GGML_TYPE_Q8_0`; AVX2 kernel actually dispatched on this i5-12600K `C/ggml/src/ggml-cpu/arch/x86/quants.c:1000-1044`; scale applied per block in fp32). Strata's CPU path dots bf16-rounded fp32 activations in fp32 FMA (`S/nc_engine.cu:2823-2825`; `S/nc_cpu_mxfp4_avx2.cpp:142-152`) and its GPU decode path uses bf16 activations with **atomicAdd** output accumulation (`S/nc_kernels.cu:3338,3533,3927-4019`) — non-deterministic summation order run-to-run. Per-element error magnitudes are comparable (~0.1–0.4%) but **independent**, so expert outputs differ by roughly the quadrature sum, compounding over 28 MoE layers; chonk shares the reference's exact kernels and has near-zero expert-side divergence.

*Minimal fix plan:* no one-line fix. Parity-exact option: quantize Strata's CPU expert latent to q8_0 (fp16 scale, round-to-nearest) and do integer dots mirroring `arch/x86/quants.c:1000-1044`. Cheap diagnostic first: rerun the gate with `NC_DEVICE_ROUTE=0` (all experts CPU AVX2) to isolate the GPU-bf16-expert and atomicAdd terms; make GPU accumulation deterministic (per-expert partials, then ordered sum).

---

## 4. Secondary findings (real, but bounded or latent for this measurement)

- **Shared mutable expert profile across the 8 chunk processes.** The omni4pre8 run-era harness passed `--expert-profile <DEV_ROOT>/kld-tmp/nemochonk/eprof-arm8.eprof` (harness.txt `cand_args`) and all 8 `strata-c*.log` end with `eprof: flushed 28 x 512 hit counts` to that same path — each chunk process loaded the previous chunk's write-back, so GPU-resident expert *identity* (hence CPU-AVX2 vs GPU-tensor-core path mix) could drift between chunks. Slot count stayed 74/512 in all 8 logs. Plausible minor contributor to per-chunk variation; the live harness now copies the profile per run, but per-chunk copies with recorded initial/final hashes are still needed. (Same defect class wave-8 already closed for the WY arms; not re-litigated here.)
- **DSA top-k tie-breaking is non-deterministic in Strata** (atomicAdd completion order, `S/nc_kernels.cu:2358-2366,2509-2518`; indices never sorted) vs chonk's deterministic lowest-column fill (`C/ggml/src/ggml-cuda/top-k.cu:217-247`), and Strata's attention consumes indices in stored order while chonk converts them to an additive mask and attends in natural order (`C/src/llama-graph.cpp:3759-3782`). **Latent for this gate** (indexer inactive, §2.1); matters for >2048-token serving and for run-to-run determinism.
- **Prefill(WY) vs decode(recurrence) GDP paths are algebraically identical but not bit-identical** (`S/nc_kernels.cu:1690-1691` claim vs different summation orders `:1545-1547` vs `:1633-1634`; WY fp32 SGEMM `:1898` with `CUBLAS_DEFAULT_MATH` `S/nc_engine.cu:4059`). Subsumed by RC-2b; `STRATA_NC_GDP_WY_MIN_T` (default 32, `S/nc_engine.cu:60-68`) exists if bit-consistency is ever wanted.
- **Decay lower-bound semantics differ** (Strata always applies `fmaxf(g_log, decay_lower_bound)` `S/nc_kernels.cu:1523`, loaded only from the safetensors JSON path `S/nc_config.hpp:311-313`; chonk clamps `[ssm_decay_min, 0]` only if `< 0` `C/src/models/nemochonk.cpp:430-431`). **Likely a no-op for this model**: the GGUF carries no decay/lower-bound key (read-only header parse), so both sides default to no clamp.
- **E8M0 e=0/e=255 special cases** (§2.3) — spec-compliance fix indicated, zero measured impact on this model's data.
- **Argmax leading-NaN mapping** (§2.7) — latent.

---

## 5. Caveats — what this audit did not establish

1. **All root-cause ranking above is static source analysis plus read-only log recomputation.** No candidate was re-run; no GPU was touched. Impact estimates are mechanism-based, not measured.
2. **The Strata row remains top-1-only and unpaired with no candidate KLD** (`omni4pre8/README.md`; `kld.jsonl` `metric = "top1-only (window hashes)"`). Per repo policy this row cannot be reported as a passed or failed quality gate; nothing here changes that status, and no candidate KLD pass is claimed.
3. **The chonk run4 KLD command line is not fully recorded** — in particular whether it used `--cpu-moe` (which would make its expert kernels identical to the reference's). RC-3's attribution is conditional on that; the run4 logs record only `computing over 8 chunks, n_ctx=1024, batch_size=512` and the q8_0-KV/compact-GDP3 header (`task-output.txt:67`).
4. **BOS impact magnitude is bounded, not measured** (≤~1 pp by the chunk-deficit correlation argument in RC-2a); the fix is indicated regardless because it restores strict comparability.
5. **E8M0 special-case absence was sampled** (~1.23M blocks, ~2–3% of three expert tensors), not exhaustively scanned.
6. Runtime dispatch details not traced: which fattn variant chonk selected per phase, whether CUB DeviceTopK was compiled in, whether the WY workspace allocation succeeded in the gate run (fallback is silent, `S/nc_engine.cu:4532-4544`), and binary-vs-source identity of the reference binary (harness records its sha256; not rebuilt here).
7. The wave-8 audit's closed measurement defects (shared-profile WY arms, lock domain, cold-pass contamination, unpaired-band arithmetic) were not re-examined except where the run4 evidence required it.

---

## 6. Recommended next steps (ordered)

1. **One-line BOS fix** in the scorer (`sids[0] = TekkenTokenizer::ID_BOS` before `S/nc_main.cpp:824`) — restores strict reference comparability for chunks 1–7.
2. **Prefill-mode scoring path** (per-position dump over one 1024-token forward per chunk) so candidate rows come from the same execution mode as the reference; this also removes decode-only noise terms (atomicAdd, device-routed bf16 GPU experts) from the measurement.
3. **Per-chunk profile isolation** with recorded initial/final eprof hashes (extend the live harness's per-run copy to per-chunk copies).
4. **Re-run the gate** (with candidate full-vocab logits if the new scorer emits them, enabling a real KLD row and a paired McNemar against the floor) to re-baseline the gap after fixes 1–3.
5. **A/B the RC-1 activation-precision items one at a time** (F32 GDP q/k/v → F32 decay/beta → F32 mixer outputs → F32 residual boundaries), then **RC-3** (q8_0 expert activations / `NC_DEVICE_ROUTE=0` diagnostic). Each is a small isolated change with an existing fp32 path (`nc_linear_f32`, `S/nc_kernels.cu:1299`) to build on.
6. **Do not spend effort on:** indexer/top-k precision (inactive below 2048 tokens — revisit only for long-context serving), KV type (bf16 already closer to the f16 reference than q8_0), MXFP4 weight decode (bit-exact), or fast-math (parity).

---

## Appendix A — verification commands run (all read-only, CPU-only)

```bash
# Evidence and configuration
cat logs/results/nemochonk-20261218/chonk-ab/run4/{chonk-kld-8chunk.log,task-output.txt,driver.log}
cat logs/results/nemochonk-kld-20261218-omni4pre8/{README.md,harness.txt,tokens.txt,strata-c0.log}
# chonk applied patches (working-tree diff; saved as working artifact /tmp/<WORK_DIR>, not a deliverable)
git -C vendor/llama.cpp-chonk diff            # 1263 lines; patches 01/02/05/06 verified in it
git -C vendor/llama.cpp-chonk status --short
diff vendor/llama.cpp-master-next/tools/perplexity/perplexity.cpp vendor/llama.cpp-chonk/tools/perplexity/perplexity.cpp   # identical
# Reference scorer semantics (BOS substitution, chunk reset, row alignment, Same-top-p definition)
sed -n '515,610p;1675,1830p' vendor/llama.cpp-master-next/tools/perplexity/perplexity.cpp
grep -n 'n_same_top' vendor/llama.cpp-master-next/tools/perplexity/perplexity.cpp
# Tokenizer / model metadata (read-only GGUF header parse via gguf-py)
python3 -c "import gguf; r=gguf.GGUFReader('<MEDIA_ROOT>/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf'); ..."
#   -> tokenizer.ggml.pre="tekken-num3" (add_bos=true per src/llama-vocab.cpp:2688-2693), bos_token_id=1,
#      nemochnonk.attention.indexer.top_k=2048, layer_norm_rms_epsilon=1e-5, ssm.state_size=128, no decay key
grep -n -A6 'tekken-num3' vendor/llama.cpp-chonk/src/llama-vocab.cpp
head -c 30 <DEV_ROOT>/kld-tmp/nemochonk/tok/chunk{0..7}.tok     # chunk0 starts with id 1 (BOS); chunks 1-7 do not
# Harness wiring
grep -n -E 'CAND_ARGS|EPROF|score-tokens|one process per chunk' bench-models/nemochonk-kld.sh
sed -n '505,512p' bench-models/nemochonk-kld.sh
# Source identity vs run era
sha256sum vendor/strata-nemochonk-ab/src-pre/engine/src/nemochonk/{nc_engine.cu,nc_main.cpp,nc_cpu_mxfp4_avx2.cpp} | cut -c1-16
#   -> match harness.txt run-era records (db07627b331fcabc / dfab04eec0f80a25 / 34aa3272a02ae612)
# Per-chunk and per-position recomputation from the committed row (read-only)
python3 -c "import json; row=json.loads(open('logs/results/nemochonk-kld-20261218-omni4pre8/kld.jsonl').read().strip().splitlines()[-1]); ..."
#   -> per-chunk top-1, within-chunk error bins, deficit table in section 1
# Grader alignment
grep -n -E 'first = |n_scored = |j = p0' bench-models/qwen4-strata-kld.py
```

## Appendix B — audit method

Three parallel read-only source deep-dives (child agents, each instructed to verify every citation with `grep -n` and to separate static findings from measured facts), covering (1) GDP3 recurrence numerics, (2) DSA/lightning-indexer/attention precision, (3) MXFP4 dequant + KV cache + scorer/chunk alignment; plus the seat's own independent verification of the decisive alignment facts (BOS, top_k=2048, row mapping, metric definition, source-hash identity, per-chunk recomputation). All child findings were spot-checked against the trees before inclusion; load-bearing citations in §2–§4 were re-verified by the seat directly.
