# NemoChonk: reuse a long system prompt when the question changes (2026-12-23)

**Result: a new question after the same 2,000-token system prompt now starts in 0.24 s instead of 2.1 s.** The cost is about
0.3 s more on a brand-new 2,000-token prompt. Pushed to `carteakey/megachonk`, branch `megachonk-v21-p0` (`5355c51..b681125`).
The live build is still `5355c51`.

## What changed

NemoChonk's recurrent state cannot be rewound, so the server can only go back to a saved checkpoint. There was none right
before a user message, so a different question meant reading the whole system prompt again.

- `071cb52`: the NemoChonk parser marks user messages, as llama.cpp `#35511` does for Ministral 3. The server saves a checkpoint there.
- `b681125`: only split the prompt there when at least 1,024 tokens have passed since the last checkpoint. Each split costs one
  more pass over the experts, so short prompts and normal follow-up turns stay in one batch.

## Result

Pair `c3.1`: base (`5355c51`) then the final version (`split2`), back to back, 24 pinned layers, no render seen. Medians:

| Case | Before | After |
|---|---:|---:|
| New question, same 2,000-token system prompt: tokens read | about 2,050 | 11 to 13 |
| Same, reading time | 2.10 s | **0.24 s** |
| New 2,000-token prompt (8 samples) | 2.47 s | 2.82 s |
| Follow-up turn in a long chat (9 samples) | 0.32 s | 0.35 s |

- The greedy answers were identical in both arms (`*.c3.1.texts.json`).
- An earlier pair (`c1`) showed a smaller cost on new prompts: 2.58 s before, 2.70 and 2.71 s after.
- With a 13,369-token system prompt (`r2`, `r3`, first rule `split`), a new question took 0.24 to 0.26 s instead of 2.3 to 2.6 s.

## Limits

- One clean pair. Runs `r1` to `r3` and `c2` overlapped video renders or had little free RAM, so use them for token counts, not times.
- `next` (llama.cpp `#25592` on top) was dropped; `split` is an earlier form of the 1,024-token rule.
- Not tested with images or tools.

Files: `reuse_test.py` (test), `baseline.sh` (the clean pair, with a render watcher), `runs.jsonl` (all runs), `*.server.log`.
