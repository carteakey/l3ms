# NemoChonk: out of GPU memory in long replies (2026-12-23)

The live server aborted three times with `CUDA error: out of memory` in `cudaGraphInstantiate` (13:59, 14:06, 14:16), each
about 5,000 tokens into a reply. Free GPU memory fell steadily while writing: 444 MiB early on, 226 MiB at 2,450 tokens,
48 MiB at 4,781, abort just after 5,224.

`LLAMA_CHONK_GRAPH_CACHE=1` keeps unused CUDA graphs for 10 minutes instead of 10 seconds. The scheduler reallocated its
graph every 6 to 7 seconds in these replies, so old graphs piled up. Earlier tests missed it: the longest reply found in their logs was 520 tokens.

| Graph cache | Tokens written | Free GPU memory | Writing t/s |
|---|---:|---|---:|
| 1 (live replies from Pi) | about 5,000, then abort | 444 falling to under 48 MiB | 34.5 to 40.9 |
| 0 (`long-reply.py 9000`) | 9,000, finished | 502 to 500 MiB, flat | 41.5 |

Not a controlled speed comparison: prompts, pinned layers (24 or 25 against 27) and other load differed.
Not run: the quality gate with the cache off, long prompts, and the vision profile.

Same day: the start script now refuses to load unless all 28 expert layers fit in RAM (52,340 MiB free, 55,640 with images).
Checked through the router at 49,261 MiB free: refused, HTTP 500. A later start at
52,490 MiB free pinned 28/28 layers (45,696 MiB), with `pageable:0.00GiB`, `in_graph=1`, and answered a short prompt. The engine
reported 3.3 GiB of RAM left while serving, below the 6 GiB reserve. No speed was measured at 28 layers.
