# RTX 4070 12 GB MTP Tuning Sweep on MegaChonk v2.0 (2026-12-21)

- **Engine:** `vendor/llama.cpp-chonk` (`carteakey/megachonk @ b6a31fc`, `v2.0.0-ada`)
- **Target:** `/mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf` (`-c 131072 -b 4096 -ub 2048`, `q8_0` KV, `BORROW=0`, `--load-mode auto`, `RESERVE=6144`, `MemorySwapMax=0`, `swap_peak=0`)
- **MTP Draft:** `/home/kchauhan/models/V3sr/mtp-NemoChonk-Nano-Q3Kout-Q2Kexp.gguf` (`1,820.95 MiB`: `432 MiB` `token_embd`, `330 MiB` `output`, `1,008 MiB` `ffn_up/down_exps`, `51 MiB` dense)

## Results

| Arm | Key Flags / Env | MoE Slots | Steady Decode | `pp4096` / `pp16k` | Pos-0 Acc / Mean Len | Decode Hit Rate | Peak VRAM / Min RAM | Verdict |
|---|---|---:|---:|---:|---:|---:|---:|---|
| **`nodraft_ref`** | `--moe-cache-fit -fitt 512` | **`1,181`** | **`40.49 t/s`** | **`945.8` / `1,078.4 t/s`** | — | **`62.90%`** (`651 GiB`) | `11,591` / `7,155 MiB` | **WINNER (promoted)** |
| `mtp_strict_n2_p85` | `-otd tok+exps=CPU`, `n=2`, `KEEP_P=0.85`, `MIN_DEPTH=0`, `STRIDE=8` | `958` | `35.82 t/s` | — | **`90.2%`** / `2.23` | `54.65%` | `<11.8 GiB` | Best MTP (`+23%` over stock gate), still `-11.5%` vs no-draft |
| `mtp_strict_n1_p80` | `-otd tok+exps=CPU`, `n=1`, `KEEP_P=0.80`, `MIN_DEPTH=0`, `STRIDE=8` | `958` | `35.41 t/s` | — | `84.1%` / `1.84` | `56.33%` | `<11.8 GiB` | Safe, `-12.5%` vs no-draft |
| `mtp_cpu_exps_n4` | `-otd tok+exps=CPU`, `n=4`, default gate, `STRIDE=8` | `906` | `29.16 t/s` | `947.0` / `1,046.9 t/s` | `59.3%` / `2.00` | `47.24%` (`1,073 GiB`) | `11,815` / `5,900 MiB` | Zero OOM, `-28%` vs no-draft |
| `mtp_hot128_fullhead_n4` | `CHONK_PARTIAL_MTP_HOT=128`, `-otd tok=CPU`, `n=4`, `STRIDE=8` | `876` | `27.20 t/s` | `963.4` / `1,053.6 t/s` | `46.1%` / `1.69` | `47.59%` (`1,211 GiB`) | `11,809` / `5,853 MiB` | Zero OOM, pruning drops pos-0 acc `-13 pp` |
| `mtp_all_cpu_n3` | `-ngld 0`, `n=3`, `STRIDE=8` | `1,116` | `25.56 t/s` | `949.2` / `1,046.5 t/s` | `58.2%` / `1.97` | `53.76%` (`934 GiB`) | `11,823` / `5,931 MiB` | Zero OOM, CPU `output.weight` costs `16.7 ms/draft` |
| `mtp_hot64_h32k_*` | `CHONK_PARTIAL_MTP_HOT=64`, `LLAMA_DRAFT_HEAD_ROWS=32768` | `948–957` | `24.9–28.3 t/s` | CUDA graph crash | — | — | `11,809–11,857 MiB` | Crashed in CUDA graph capture on `pp4096` |

## First-Principles Takeaway

- Moving MTP `token_embd` (`432 MiB`) + `ffn_up/down_exps` (`1,008 MiB`) to CPU (`-otd "token_embd\.weight=CPU,ffn_.*_exps=CPU"`) plus `LLAMA_CHONK_ROLLBACK_STRIDE=8` completely eliminated our earlier 12 GB OOM crashes while keeping `pp16k > 1,046 t/s` and `4.1 ms` draft latency.
- Raising the confidence gate to `LLAMA_SPEC_MTP_KEEP_P=0.85` (`MIN_DEPTH=0`, `n_max=2`) lifted pos-0 acceptance to `90.2%` (`mean acc len = 2.23`) and decode from `29.2 -> 35.8 t/s`, proving why PCIe-offloaded MoE needs a much higher draft-confidence floor than VRAM-resident MoE: every rejected draft token still pulls missed experts across PCIe 4.0 x16 and evicts active slots from a 34-slot/layer cache.
- Even at `90.2%` acceptance, the remaining `381 MiB` GPU MTP footprint (`output.weight` + dense layer) + rollback reserve cost `223` MoE cache slots (`1,181 -> 958`) and dropped cache hit rate from `62.9% -> 54.7%`. Sharing target `output.weight` (`-330 MiB`, P1 in `docs/nemochonk/mistral-vllm-fork-audit-20261221.md`) is the missing piece needed for MTP to beat no-draft on 12 GB.
