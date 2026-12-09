**Speculative decoding, not better quants**

I've been running a 35B MoE (about 3B active per token) on a 12 GB 4070 for a few weeks, and the thing that surprised me is where decode time actually goes.

At Q4 with experts offloaded to system RAM, I expected quantization tweaks to be the big lever. They weren't. Dropping from Q4_K_M to Q3_K_M bought me roughly 6% tokens per second, and fusing the attention projections added another 3%. Both helped, but neither moved the needle, because the bottleneck isn't VRAM bandwidth. It's the round trip to CPU experts and the PCIe traffic behind it. Every token pays that cost whether the weights are 4 bits or 3, so shrinking them doesn't shrink the wait.

Speculative decoding with a 0.5B draft model on the same card got me 1.9x. Once you see why, it's obvious: when you're bound on weight movement, verifying four draft tokens costs barely more than generating one. You're already dragging the active experts across the bus, so you might as well get several tokens out of the trip. Acceptance sat around 62% on prose and fell to about 40% on JSON, where the draft model keeps guessing wrong at structural tokens.

**What broke**

I turned on CUDA graph capture for the draft model to claw back kernel launch overhead, and generations started going quietly wrong after a couple hundred tokens. No crash, no error, just drift into nonsense. Repro was clean, so I bisected it, and it turned out the MoE router indices were being captured as static tensors. After the first step, every later token got routed to stale experts. Disabling capture on the expert layers while keeping it for attention fixed things. I gave up maybe 8% throughput to get correct output, which is a trade I'd make again.

Lesson I'm taking: profile the data movement before you touch the bit width.