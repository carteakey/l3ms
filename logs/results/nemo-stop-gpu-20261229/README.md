# NemoChonk GPU-Vision STOP Cancellation Check: adastrata develop (2026-12-29)

## 1. Pin & Setup

- **Source / Tag:** `carteakey/adastrata` `develop` (`ba0171802`, `build-ncx/strata-nemochonk` carrying `d65c59f33` from `5a3b8b8c8` / PR `#11861`)
- **Hardware & Power State:** RTX 4070 12 GB (`sm_89`, driver `620.85.02`), i5-12600K (`governor=performance`, `EPP=performance`, `no_turbo=0`), 64 GB DDR5-5200 (`llama-swap.service` stopped via `maintenance/gpu-slot.sh run --router-down`). Full frontmatter in [`run.log`](run.log).
- **Model / Profile:** `nemochonk-95b-a7b-iq3s-vision` (`NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-IQ3_S.gguf`, 128K `q8_0` elastic KV, DMTP-5, `NemoChonk-Nano-95B-A7B-Vision.strata`, `NCX_IMG_CACHE_MIB=0`, `NCX_VISION_BORROW=1`)
- **Harness:** [`stop_gpu.py`](stop_gpu.py) over the `ncx --serve` stdio protocol with full `stderr` capture (`stderr-gpu-borrowed.log`, `stderr-gpu-resident.log`) to prove GPU vision executed (zero CPU fallback) and verify both follow-up text and follow-up image token identity after `STOP`.

## 2. Measured Results

| Mode | Vision setup & pool | Vision encode path (`stderr`) | Case 1: 3-image `STOP` at `0.35 s` | Case 2: 1-image + 21K prefill `STOP` at `2.5 s` | Post-STOP recovery (text & image) | Verdict |
|---|---|---|---|---|---|---|
| **GPU-borrowed** (`--vision-mode cpu`, `NCX_VISION_BORROW=1`, 12 GB daily mode) | `0.00 GiB` permanent vision VRAM, `1.75 GiB` RAM, **2,849** hot slots (`25.0 GB/s` link) | **`GPU-borrowed` (4/4 encodes, `2.05–2.19 s`, 0 CPU fallbacks)** | Stopped after image 1 of 3 in **`2.145 s`** (`DONE 0 24590 0.00 0.00 stopped`); images 2–3 skipped | Stopped mid-prefill in **`2.767 s`** (`DONE 0 22198 2757.22 0.00 stopped`); `restored 876 experts` | **8/8 exact text tokens** (`[1097..3000]`) AND **8/8 exact image tokens** (`[21913..91879]`) after both stops | **PASS** |
| **GPU-resident** (`--vision-mode gpu`) | `1.68 GiB` permanent vision VRAM, **1,937** hot slots (`-912` slots) | N/A | N/A | N/A | `ERR image_failed CUDA: out of memory at cudaMalloc(&act, off)` on baseline `1288×728` image | **OOM on 12 GB** |

Raw structured output in [`results.jsonl`](results.jsonl), full protocol trace in [`run.log`](run.log), and `stderr` proofs in [`stderr-gpu-borrowed.log`](stderr-gpu-borrowed.log) and [`stderr-gpu-resident.log`](stderr-gpu-resident.log).

## 3. Mechanism (Why)

In `engine/src/nemochonk/ncx/ncx_serve.inc:888-936`, the 12 GB daily serving path (`--vision-mode cpu` with `NCX_VISION_BORROW=1`) keeps the 1.75 GiB vision encoder in host RAM and calls `borrow_vision_arena()` to temporarily evict expert-pool slabs for each GPU vision encode (`~2.05 s` per `1288×728` screenshot). When `STOP` arrives during a 3-image batch, `if (stop_req()) break;` exits the image loop immediately after the active encode finishes, `restore_vision_arena(vis_ev)` always runs before `continue` (preventing any VRAM leak or pool corruption), and subsequent text and image turns reproduce bit-exact greedy tokens.

By contrast, forcing `--vision-mode gpu` pins `1.68 GiB` of vision weights permanently in VRAM (`-912` hot expert slots) and leaves insufficient unreserved VRAM for the temporary activation workspace (`cudaMalloc(&act, off)`) on a `1288×728` screenshot.

## 4. Verdict & Revisit Condition

- **Verdict:** **PASS (NemoChonk GPU-Vision `STOP` Cancellation Gate Closed on `develop`).** Confirms `d65c59f33` (`5a3b8b8c8` / PR `#11861`) cancels cleanly and recovers identically on the real 12 GB `GPU-borrowed` vision path, and confirms `--vision-mode gpu` must remain disabled on 12 GB.
- **Revisit only if:** `ncx_serve.inc` image batching (`NCX_IMG_SUPER=1`), `borrow_vision_arena()`, or `stop_req()` handling is modified, or when qualifying NemoChonk for promotion (full-vocabulary KLD + individual patch ablations remain the last open gate).

## 5. Serving Impact & Links

- **Serving impact:** Serving unchanged (`vendor/strata-ncx-0244/build-ada/strata-nemochonk` stays live until full-vocab KLD + ablations close). `llama-swap.service` restored `active` (`health: OK`) after the run.
- **Model living page:** [`docs/nemochonk-95b-a7b-internal.md`](../../../docs/nemochonk-95b-a7b-internal.md) (`[E22]`)
- **Fork ledger:** `vendor/adastrata-integration/docs/ADA_FIXES.md`
- **Raw artifacts:** [`stop_gpu.py`](stop_gpu.py), [`results.jsonl`](results.jsonl), [`run.log`](run.log), [`stderr-gpu-borrowed.log`](stderr-gpu-borrowed.log), [`stderr-gpu-resident.log`](stderr-gpu-resident.log)
