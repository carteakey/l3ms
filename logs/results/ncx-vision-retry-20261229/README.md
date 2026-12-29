# NemoChonk resident GPU vision allocation retries

## 1. Pin & Setup

On 2026-12-29, tested the allocation changes from [Strata 431060661](https://github.com/Niko1221/Strata/commit/431060661661c2855aa2df17c1a9fce57a011451) on the RTX 4070 12 GB with the daily IQ3_S weights, 128K q8_0 KV, DMTP-5 and three conversation checkpoints. The [fixture](../nemochonk-iq3s-vision-20261224/dashboard.png) produces a 1288 × 728 input with 1,196 image tokens. Image caching was disabled. See [environment](env.txt).

The control uses the pinned e48a72cf4 binary in GPU-resident mode. The [trial](https://github.com/carteakey/adastrata/commit/7499489cfcfd97e9bc991635254e0d56923cce66) recompiles only ncx_vision.cu against e4d9296f5 objects with sm_89. The opt-in switch NCX_VISION_RETRY=1 halves the number of attention heads per pass on allocation failure, then retries in BF16. The port excludes upstream CPU fallback, cancellation, caching and probe changes. A CPU fallback would mask the GPU fit failure.

## 2. Measured Results

| Mode | Resident expert slots | Outcome |
| --- | ---: | --- |
| GPU resident, pinned control | 1,937 | First image failed during activation allocation |
| GPU resident, retry enabled | 1,937 | All six allocations failed |
| GPU borrowed, retry enabled | 2,849 | 4 GPU encodes in 2.05–2.16 s each, zero CPU fallbacks. Both STOP cases recovered all 8 text and 8 image tokens. |

The [allocation log](receipts.txt) records 279.4 MiB free. At four, two and one heads per pass the FP32 requests were 1,250.2, 900.9 and 726.3 MiB. The BF16 requests were 808.6, 546.6 and 415.7 MiB. [check_layout.py](check_layout.py) independently sums the aligned buffers and checks every recorded request. See [results](results.jsonl).

## 3. Mechanism (Why)

The smallest request still exceeds available VRAM by 136.3 MiB. Reducing the attention chunk only shrinks the score and probability buffers. Other activations remain allocated. The daily mode stores encoder weights in host RAM and temporarily borrows expert memory for GPU encoding. It never reaches this resident allocator.

## 4. Verdict & Revisit Condition

**Not carried.** The trial failed the fit gate. No throughput or quality improvement is claimed. Revisit only if a resident configuration can free enough space to fit the smallest request plus headroom and justify the lost expert slots.

## 5. Serving Impact & Links

Keep the [daily profile](../../../docs/nemochonk-95b-a7b-internal.md) unchanged. The fork ledger is in docs/ADA_FIXES.md. The experiment is archived under `cand/2026-12-29/ncx-vision-retry`.

To replay, copy [trial.py](trial.py) into a fresh temporary directory alongside the tagged ncx executable. Run from the serving L3MS root through `maintenance/gpu-slot.sh run --router-down` with `python3 -B /path/to/temp/trial.py control candidate borrowed`. The harness imports the [earlier STOP checks](../nemo-stop-gpu-20261229/stop_gpu.py). The two resident OOM results are recorded as failed arms even when the harness exits successfully.
