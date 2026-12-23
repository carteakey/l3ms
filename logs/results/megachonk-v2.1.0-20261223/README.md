# MegaChonk on chonk.cpp v2.1.0 against live (2026-12-23)

**Result: v2.1.0 is level with live or about 2% faster at writing, with the same quality and full recall at 122K.** It is on
`carteakey/megachonk`, branch `megachonk-v2.1.0-ada`, and **live since 2026-12-23** for text and images. "Live" below means the build before it, `5355c51`.

Setup: text settings of the live launcher, 128K, `-ub 2048`, CPU/PCIe split 50% with 4 threads, borrow off, 24 pinned layers and
1,159 expert slots in every arm.

## Speed (runs `s2`, in this order, no render seen)

| Run | Write t/s | Read 4K | Read 14K | Read 41K |
|---|---:|---:|---:|---:|
| live | 51.3 | 835 | 1,175 | 1,174 |
| v2.1.0 | **52.3** | 764 | 1,125 | 1,184 |
| live | 51.1 | 769 | 1,116 | 1,140 |
| v2.1.0 | **52.2** | 811 | 1,174 | 1,153 |

- Write is the mean of three 384-token answers after warmup.
- Reading shows no difference beyond run-to-run spread.
- On 2026-12-22 v2.1.0 measured 46.7 and 48.5 against 49.3 and 49.0 live, so treat the 2% as "level", not as a gain.
- Another session's job was waiting for the GPU slot during the test, but ran nothing. Load average was 2 to 5.

## Quality (limit: KLD 0.013)

| Shape | Mean KLD | Same top word |
|---|---:|---:|
| 1K, `-ub 1` (uses the split) | 0.003257 | 98.068% |
| 4K, `-ub 2048` | 0.002890 | 98.241% |

Both match the figures on record for live. The 4K live figure comes from an earlier build, `e9ecaac`.

## Recall (eight hidden codes)

| Prompt | Found | Read t/s | Write t/s |
|---:|---:|---:|---:|
| 20,322 tokens | 8 of 8 | 622 | 45.2 |
| 122,110 tokens | 8 of 8 | 701 | 43.1 |

Peak VRAM 11,596 MiB.

## Tools, images and a long chat (`prelive/`, real launcher and `llama-swap.yaml` flags)

| Test | v2.1.0 | Live |
|---|---:|---:|
| Tool calls, JSON answers, forged instructions, tools after a long system prompt | 23 of 23 | 23 of 23 |
| Images: numbers, colours, positions, follow-ups, two images, long system prompt, text after images | 14 of 14 | 14 of 14 |
| Agent-like chat, 30 tool reads, 60K tokens, 5 stopped replies, one switch to another chat | all steps passed, 6 of 6 codes | not run |

These v2.1.0 results are for `3a611eb` (files in `prelive/3a611eb/`). The long chat ran 11 minutes with no crash or error line and flat VRAM. With the checkpoint fix, a new tool question after the same
2,000-token system prompt took 0.23 s to read against 2.4 to 2.8 s on live.

## Reading a whole 40K chat again (`prelive/reread.py`)

The same 38,714-token, 20-turn chat, read first, then again after a short other chat. Tokens per second, with MiB read from disk:

| Free RAM while serving | v2.1.0 first | v2.1.0 again | Live first | Live again |
|---|---:|---:|---:|---:|
| 5.3 to 6.5 GB | 313 (48,879) | 274 (65,193) | 309 (64,311) | 205 (40,915) |
| 6.5 to 8.4 GB (v2.1.0), 9.5 to 11 GB (live) | 653 (9,960) | 677 (2,751) | 666 (10,522) | 808 (1,675) |
| 10.4 to 11.5 GB, both | 760 (3,063) | 791 (718) | 775 (7,826) | **957** (327) |

- **Low RAM was the cause of a 199 s re-read in the long chat.** Four unpinned layers (6.5 GB) were read from disk on every pass, on both builds.
- **With enough RAM, v2.1.0 re-reads a whole chat about 17% slower:** 49 s against 40 s in the one fair pair. It uses 30 batches where live
  uses 20, because the checkpoint fix also split a long prompt about every 8,000 tokens. Fixed below.
- This only matters when the whole chat is read again, for example after switching chats. Normal follow-up turns read only the new text.

### Fixed: split only at the latest user message

The splits came from a second rule, one at any user message more than 8,192 tokens after the last checkpoint. It is removed; only the split at the latest user
message stays. Same chat, 24 pins, order live, new, new, live:

| Run | First, t/s | Again, t/s | Batches in three requests |
|---|---:|---:|---:|
| Live | 693 | 834 | 20 |
| New | 743 | 844 | 22 |
| New | 869 | 954 | 22 |
| Live | 854 | 957 | 20 |

**The new rule is level with live.** The gain is kept: a new tool question after the same long system prompt still reads in 0.23 s. Tools 23 of 23
and images 14 of 14 passed again. The long chat passed too: all 62 steps, 6 of 6 codes, 60K tokens in 353 s, at least 8.7 GB
of RAM free. Coming back from another chat, it read 40,261 tokens again in 43 s (199 s before, when RAM was short). The first read of the first "New" row started with 6.5 GB free, below the 7 GB limit; it was not slower.

## Go-live check (`golive.sh`, through llama-swap)

Both profiles ran the new engine. Text: reply, two tool calls (the second read in 0.23 s), 500 tokens at 52.3 t/s. Image: number and colour correct.

Speed, quality and recall above were measured on `3a611eb`, before the last split rule. The GPU library is identical, and only the
prompt splitting in the server changed.

## Commits

Final: local `aab16ac`, pushed `c9fca8d`. First push, before the last fix: local `3a611eb` in `vendor/llama.cpp-chonk-v21`, pushed `faf0e49`, local branch `megachonk-v2.1.0-ada-public`. The files are
identical. GitHub refused `3a611eb` because it starts from a shallow llama.cpp clone, so the same 14 commits were replayed on
the parentless base (`b9e330b`) that the other public branches use.

Files: `check.py`, `speed2.sh` (run `s2`), `runs.jsonl`, `recall/`, `kld-*.log`. The `s1` speed rows were stopped on purpose; ignore them.
