# NemoChonk Strata v0.2.47 cherry-picks (#12228 prefetch + P18/P19/P16)

## 1. Pin & Setup

- **Source / Tag:** `carteakey/adastrata` `develop` `90a1ee765` (`f0923e833` from Strata `cace6579e` `#12228` + `90a1ee765` from Strata `523a4f2ae` P18/P19/P16)
- **Hardware & Power State:** recorded in `before.env`
- **Model / Profile:** `nemochonk` (`nemochonk-95b-a7b-iq3s-vision`, `GSQ-RCO-IQ3_S`, 128K `q8_0`, DMTP-5, `--conversation-cache-ckpts 3`)
- **Baseline vs Candidate:** live pinned `e48a72cf4` (`9bc0f091...`) vs `90a1ee765` (`61b8529a...`), matched CLI flags and env

## 2. Measured Results

### Private-router bracket (`live -> candidate -> live`)

| Arm | Hot slots | Steady decode (tok/s) | Long TTFT (s) | Min free VRAM (MiB) | Link (pinned / engine GB/s) | Response hashes | Checks |
|---|---:|---:|---:|---:|---|---|---|
| `nemochonk-before` | 2,850 | **78.83** | 9.551 | 167 | 25.01 / 24.8 | baseline (14/14) | pass |
| `nemochonk-candidate` | 2,839 | **79.02** | 8.883 | 169 | 24.93 / 25.0 | 13/14 | pass |
| `nemochonk-after` | 2,850 | **78.87** | 9.538 | 167 | 25.02 / 23.8 | 14/14 | pass |

- Hot pool seeding: `54.5 s` (`2,839` slots) vs `56.5 s` (`2,850` slots).
- `GPU-borrowed` image encode (`1288×728`): `2,173.0 ms` (`3.245 s` TTFT) vs `2,190.8 ms` (`3.291 s` TTFT).
- Only the `image` response hash differed; all 13 text prompts matched live bit-for-bit.

### Full-vocabulary teacher-forced KLD gate (`kld.jsonl`, 1,024 positions × 262,144 vocab, explicit `q8_0`)

| Arm | Top-1 Agreement | Mean KLD | P99 KLD | Next-Token Accuracy |
|---|---:|---:|---:|---:|
| `reference` (live `e48a72cf4`) | `100.000%` | `0.000000` | `0.000000` | `64.062%` |
| `floor` (repeat) | `100.000%` | `0.000000` | `0.000000` | `64.062%` |
| **`cand-default`** (`NCX_IQ_PP_INT8` ON) | `97.852%` | **`0.003373`** | `0.025043` | **`64.258%`** (`+0.20 pp`) |
| **`cand-iq-pp-off`** (`NCX_IQ_PP_INT8=0`) | **`100.000%`** | **`0.000000`** | `0.000000` | **`64.062%`** |

Gate thresholds: KLD `< 0.013` (`3.9×` headroom), `next_acc` within `SE = 1.50 pp` (`+0.20 pp`).

## 3. Mechanism (Why)

`#12228` (`cace6579e`) reads VRAM-pool experts ahead in parallel during startup seeding (`-2.0 s` on warm cache; `-14.4 s` in the cold raw `v0.2.47` screen). P18 (`NCX_IQ_PP_INT8=1`, default ON for `sm >= 80`) runs direct INT8 Tensor Core prompt GEMM on IQ trunk projections during prefill, cutting 18K `notes_ttft` by `-6.9%` (`-0.66 s`) at a measured KLD cost of `0.003373` vs `e48a72cf4` (`0.000000` with `NCX_IQ_PP_INT8=0`, proving it is the sole numerical delta). Local `ncx-pcie-wakeup-retry` (`25.0 GB/s`) and `ncx-vision-borrow-and-stop` remain intact; raw upstream `v0.2.47` regressed to `6.7 GB/s` cold link and ran `--vision-mode cpu` on CPU (`44.4 s`).

## 4. Verdict & Revisit Condition

- **Verdict:** `Promoted` (`vendor/adastrata-releases/61b8529a5b7900407ed8c091446a1ce577b3650f16d4467cf6f2e8f6559cc29e/strata-nemochonk`).
- **Revisit only if:** upstream Strata lands Ada `sm_89` `NCX_W2_COLSKIP`, fixes the `6.7 GB/s` cold-link probe, or a future NemoChonk quant replaces `GSQ-RCO-IQ3_S`.

## 5. Serving Impact & Links

- **Serving impact:** `nemochonk-95b-a7b-iq3s-vision` now points `"exe"` at `vendor/adastrata-releases/61b8529a5b7900407ed8c091446a1ce577b3650f16d4467cf6f2e8f6559cc29e/strata-nemochonk`. Rollback: restore `"exe"` to `vendor/adastrata-releases/9bc0f0910d14cfe5c2874e0a98033ad61523093e0481645dac424ebaf3e55f98/strata-nemochonk` (kept on disk) or `vendor/strata-ncx-0244/build-ada/strata-nemochonk`, or set `NCX_IQ_PP_INT8=0` to disable INT8 prompt GEMM.
- **Model living page:** [`docs/nemochonk-95b-a7b-internal.md`](../../../docs/nemochonk-95b-a7b-internal.md)
- **Fork ledger:** `vendor/adastrata-integration/docs/ADA_FIXES.md`
