# NemoChonk IQ3_S Full-Vocabulary Quality Gate & Promotion: adastrata develop (2026-12-29)

## 1. Pin & Setup

- **Source / Tag:** `carteakey/adastrata` `develop` at `e48a72cf4` (`v0.2.20-poly.12-96-ge48a72cf4`, `build-ncx/strata-nemochonk`) vs untouched live `vendor/strata-ncx-0244/build-ada/strata-nemochonk` (`3f4f6c064`, `archive/2026-12-29/ncx-0244`)
- **Hardware & Power State:** RTX 4070 12 GB (`sm_89`, driver `620.85.02`), i5-12600K (`governor=performance`, `EPP=performance`, `no_turbo=0`), 64 GB DDR5-5200 (`MemAvailable >= 43,000 MiB` before every arm with `llama-swap.service` stopped via `maintenance/gpu-slot.sh run --router-down`). Full frontmatter in [`run.log`](run.log).
- **Model / Profile:** `nemochonk-95b-a7b-iq3s-vision` (`NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-IQ3_S.gguf`, `VOCAB=262,144`, `NCX_SPEC_CPU=0`, `NCX_SPEC_SAMPLED=1`)
- **Build & Unit Gate:** `cuobjdump --list-elf` confirms `sm_89` only; `ncx_cpu_expert_test --iq-test --threads 1,8` PASS (`0/3072` & `0/12288` AVX-VNNI vs AVX2 diff across every codec); `check-patches.sh` 8/8 `present`; `ada_profile.py nemochonk` compatible.
- **Method ([`kld_gate.py`](kld_gate.py)):** Opt-in `NCX_GOLDEN_FULL_LOGITS=1` in `ncx golden` dumps exact full-vocabulary (`262,144`-wide float32) logit rows for `1,024` scored positions (`2 chunks × 512` positions starting at offset `2048` from `/mnt/dev/kld-tmp/nemo-iq3s/c{0,1}.tids.bin`). Computes full-vocab `KL(fp16_ref || arm)`, `kld_p99`, `top1_agree`, and `next_acc` against same-GGUF `--kv fp16` + repeated FP16 noise floor + one-switch-off kernel ablations (`NCX_IQ_GROUPED=0`, `NCX_EXP_I8=0`), **and** scores all `4,094` positions against untouched live `vendor/strata-ncx-0244/build-ada/strata-nemochonk` ([`kld.jsonl`](kld.jsonl)).

## 2. Measured Results

| Arm | Full-vocab (262,144) top-1 vs `fp16-ref` (`1,024` pos) | Full-vocab KLD mean | Full-vocab KLD p99 | Next-token acc (`1,024` / `4,094` pos) | vs Untouched Live `strata-ncx-0244` (`4,094` pos) | Verdict |
|---|---:|---:|---:|---:|---|---|
| `fp16-ref` (same GGUF `--kv fp16`) | 100.00% | 0.000000 | 0.000000 | 64.45% / — | reference | reference |
| `fp16-floor` (`--kv fp16` rerun) | **100.00%** | **0.000000** | **0.000000** | 64.45% / 68.37% | 98.14% top-1, `0.00187` top-64 KLD | noise floor |
| **`develop-q8-served` (`e48a72cf4`, served `--kv q8_0`)** | **98.24%** | **0.002378** | **0.020066** | **64.06% / 68.44%** | **100.00% (`4,094/4,094`), `0.000000` KLD, `0.000000` max abs logp** | **PASS** |
| `ablation-iq-grouped0` (`NCX_IQ_GROUPED=0`) | 98.34% | 0.002223 | 0.021492 | 64.26% / 68.42% | 98.10% top-1, `0.00171` top-64 KLD | PASS (explains `~0.00015` KLD) |
| `ablation-exp-i8-0` (`NCX_EXP_I8=0`, float experts) | 98.24% | 0.002378 | 0.020066 | 64.06% / 68.44% | **100.00% (`4,094/4,094`), `0.000000` KLD, `0.000000` max abs logp** | PASS (exact no-op on IQ3_S) |

- **Pass bar check:**
  - Full-vocabulary KLD (`0.002378`) is **5.5× below** the `0.013` `q8_0`-KV yardstick.
  - Next-token accuracy (`64.06%` vs `64.45%` on `1,024` pos = `-0.39 pp`, inside the `~1.5 pp` binomial SE; `68.44%` vs `68.37%` across all `4,094` pos = `+0.07 pp`).
  - Untouched live `strata-ncx-0244` parity across all `4,094` positions is **100.00% exact (`0.000000` KLD, `0.000000` max abs logprob)**.

## 3. Mechanism (Why)

`vendor/adastrata-integration/engine/src/nemochonk/ncx/` shares byte-identical CUDA and CPU math kernels with the live `strata-ncx-0244` (`3f4f6c064`) build, adding only `d65c59f33` (image `STOP` cancellation, verified on `GPU-borrowed` in `logs/results/nemo-stop-gpu-20261229/`), `7bde81d64` (opt-in `--conversation-cache-ckpts 3`, verified `-244.2 MiB/chat` / `-61.4%` parked RAM and `2.0–3.8×` faster park/restore with `14/14` bit-exact turns in `logs/results/ncx-conv-ckpts-20261229/`), and the opt-in `NCX_GOLDEN_FULL_LOGITS=1` logging hook (`e48a72cf4`).

The entire `0.002378` full-vocab KLD vs `fp16` KV comes from `q8_0` KV quantization (~`0.00222`) plus `~0.00015` floating-point reduction order from grouped IQ prefill (`NCX_IQ_GROUPED=1`). `NCX_EXP_I8=0` produces bit-identical logits because IQ3_S routes exclusively through the dedicated IQ expert kernels (`ncx_iq_experts.cuh`).

## 4. Verdict & Revisit Condition

- **Verdict:** **Promoted (`nemochonk-95b-a7b-iq3s-vision` only, with `--conversation-cache-ckpts 3`).** All qualification gates from `docs/adastrata-consolidation.md` and `carteakey/l3ms#66` for NemoChonk are now closed: clean `sm_89` build + IQ self-tests, private-router bracket parity (`78.66` vs `78.81/78.58`, 14/14 exact hashes), `GPU-borrowed` vision `STOP` cancellation + exact text/image recovery, `--conversation-cache-ckpts 3` GPU RAM & latency win, and full-vocabulary 262,144-token KLD + ablations + `4,094/4,094` exact live parity.
- **Revisit only if:** A future upstream Strata `ncx` port modifies IQ kernels, KV compression, vision borrowing, or DMTP-5 verification.

## 5. Serving Impact & Links

- **Serving impact:** Switched `"exe"` in `vendor/strata-ncx-0244/strata-nemochonk-iq3s-vision.json` (and mirror `maintenance/configs/strata/strata-nemochonk-iq3s-vision.json`) to `vendor/adastrata-integration/build-ncx/strata-nemochonk` (`e48a72cf4`) and enabled `"--conversation-cache-ckpts", "3"`, while keeping the paired Python control `vendor/strata-ncx-0244/terminal/serve/server.py` (`dc2dbe2d1` `[IMG]` fix) and untouched rollback binary `vendor/strata-ncx-0244/build-ada/strata-nemochonk`. Rollback: restore `"exe"` back to `vendor/strata-ncx-0244/build-ada/strata-nemochonk`, remove `--conversation-cache-ckpts 3`, and run `systemctl --user restart llama-swap.service`.
- **Model living page:** [`docs/nemochonk-95b-a7b-internal.md`](../../../docs/nemochonk-95b-a7b-internal.md) (`[E24]`)
- **Fork ledger:** `vendor/adastrata-integration/docs/ADA_FIXES.md`
- **Raw artifacts:** [`kld_gate.py`](kld_gate.py), [`kld.jsonl`](kld.jsonl), [`run.log`](run.log)
