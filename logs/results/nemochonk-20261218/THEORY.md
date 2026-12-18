# NemoChonk Nano capacity and decode bounds

The AtomicChat MXFP4_MOE GGUF headers describe 95.192B parameters in 1,048 tensors. Both local SHA-256 values matched [AtomicChat's checksums](https://huggingface.co/AtomicChat/NemoChonk-Nano-95B-A7B-Preview-GGUF/raw/main/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE.sha256).

| Shard | Bytes | SHA-256 |
| --- | ---: | --- |
| 1 | 31,282,506,496 | `49135fb4e723d9f8756642bb64b0b9b3aa467a59a3498468509f462d72ab34ed` |
| 2 | 22,100,037,408 | `d8b7bbf6b827438a287b2e8472941ebcc6c9eecf4861cc7115ca918d96e90bd7` |

## Placement

Each routed expert uses two 768 × 4,096 matrices at 17 bytes per 32 weights. That gives 3.1875 MiB per expert, 1,632 MiB per layer and 44.625 GiB across 28 layers. All 56 routed tensors are MXFP4. The other 5.073 GiB are primarily Q8_0 with some F32 and F16. Leaving the 816 MiB input embedding on the host puts about 4.28 GiB on the GPU before cache and workspace. A 5,632 MiB expert cache holds at most 1,766 of 14,336 experts before overhead. It still needs a backing store for every expert.

## Optimistic short-context bounds

Using the [prior measurements on this machine](../../../docs/rtx4070-inference-ceilings.md), a GPU reading 4.28 GiB per token at 455.8 GB/s needs about 10.1 ms. Each token activates 10 of 512 experts per layer, or 892.5 MiB across the network. With all experts on the CPU, reading them at 60 GB/s takes another 15.6 ms. Serialized reads would cap decode around 39 tokens/s. Sending all those experts over a 25 GB/s PCIe link instead would take 37.4 ms alone. With a cache hit fraction h, only (1 − h) of that transfer remains.

These are estimates for a single sequence without speculation. They exclude dequantization, synchronization, SSD faults, recurrent state and attention traffic. The input embedding is a lookup. The DDR5 figure uses the older conservative measurement because the 5600 MT/s profile proved unstable. The two drives and system page cache can dominate when RAM is tight.
