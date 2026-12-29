# NemoChonk IQ3_S independent full-vocabulary check

## 1. Pin & Setup

On 2026-12-29, compare the previous serving source from adastrata tag `archive/2026-12-29/ncx-0244` (`3f4f6c064`) to the pinned release from `e48a72cf4`. Apply only the 18 logit-export lines from `git diff e48a72cf4^ e48a72cf4` to a detached worktree of the tag. Build its ncx target with CUDA sm_89, Ninja Release and NCX_BUILD_TESTS=OFF. Leave the original rollback executable intact.

Run [independent.py](independent.py) from the L3MS serving root under `maintenance/gpu-slot.sh run --router-down --who ada-independent --why "Nemo parity" -- python3 -B -u`, passing the script, instrumented reference, pinned candidate and a new JSONL output path. It reuses the dated metric and launch functions, bypassing the old driver. Both engines use the same GSQ-RCO IQ3_S GGUF, two 4,096-token teacher sequences and explicit q8_0 KV. [Runtime receipts](receipts.txt) confirm the selected precision. [Run log](run.log) records executable and teacher digests.

## 2. Measured Results

Full distributions have 262,144 entries per position. Score positions 2048 through 2559 in each sequence, 1,024 total. [Rows](kld.jsonl) and [raw float32 checksums](logits.sha256) are retained.

| Arm | Top-1 agreement | Mean KLD | Next-token accuracy |
| --- | ---: | ---: | ---: |
| Previous serving build with exporter | 100% | 0 | 64.062% |
| Reference repeat | 100% | 0 | 64.062% |
| Pinned candidate | 100% | 0 | 64.062% |
| NCX_IQ_GROUPED=0 | 97.949% | 0.001979 | 64.258% |
| NCX_EXP_I8=0 | 100% | 0 | 64.062% |

## 3. Mechanism (Why)

The [earlier experiment](../nemo-adastrata-qualify-20261229/README.md) selected the candidate as its own full-vocabulary reference and requested unsupported `fp16`. That build left KV automatic. Its KLD of 0.002378 cannot establish engine parity. Here both reference dumps match the candidate byte for byte. Disabling grouped IQ changed the distribution, with a 0.20 percentage point accuracy change inside one binomial standard error (1.50 points). The expert switch had no observable effect in this sample.

## 4. Verdict & Revisit Condition

Pass for the pinned executable. Repeat on changes to the engine, quantization or KV settings. This check covers teacher-forced text logits. Vision, STOP recovery and conversation caching have separate evidence on the model page.

## 5. Serving Impact & Links

Preserve the current profile and paired control. Only the executable path changed to a checksum-pinned copy. The later parser safeguard on develop is outside this qualification. See the [model page](../../../docs/nemochonk-95b-a7b-internal.md) and fork ledger `docs/ADA_FIXES.md`.
