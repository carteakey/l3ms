# Brief: follow-up to "Running NemoChonk 95B on a 12 GB GPU Without Quantizing It Further"

Status: the author's answers are in (2026-12-24, kept word for word in the private file `.local/nemochonk-followup-author-words-20261224.md`).
Next: the author checks this brief, then a fresh session drafts from it.

**The point in one sentence:** I argued against quantizing this model further, then made a 3-bit version my daily because it is about 1.5 times as fast
and leaves the PC usable.

**The author's angle (from their answers; use their wording from the private file)**
- They have not given up on the original format. MXFP4 running on this PC at all is still the special part; the 3-bit version is an experiment in speed.
- Most annoying: finding enough free RAM. It led to a headless mode, a text interface for l3ms, and guards that stop the model from loading when RAM is short.
- Not tested enough to feel a quality difference yet. A visual benchmark is in the works.
- Role: the heaviest, longest thinker on this machine, taking over from Qwen3.8-Flash-Next.
- To a friend: local AI was often overhyped, but it is now really useful, for example for debugging when cloud usage runs out.

**Check with the author:** the current title and one-sentence point say they changed their mind. Their answers say something softer: both versions stay.

**What happened, plainly**
- MXFP4 needed about 51 GB of free RAM and could refuse to start. The 3-bit file leaves about 13 GB free.
- The first Strata branch was the wrong engine: about 34 t/s. Upstream's newer one did 63 to 68 before any drafting.
- MTP looked bad, but the test was forcing long guesses. With the real policy it is about 16% faster. The first post says it is slower: fix that line.
- The idle graphics card was asleep when the engine measured its link, so 4 of 10 starts took the wrong path.
- Mistral reports 31 to 42 on a coding agent index for this same model from a better harness alone.

**The few numbers that carry it**

| | MXFP4 | 3-bit daily |
|---|---:|---:|
| Writing | about 53 t/s | 70 to 77 t/s |
| Reading, 14K to 18K tokens | about 1,035 t/s | 1,580 to 1,650 t/s |
| Same next word as MXFP4 | 98% (compressed KV) | 93% |

**New since the first draft of this brief:** the 3-bit version also reads images now. A 1288x728 screenshot takes 2.0 s, against 58.6 s on the CPU.

**Also wrong in the first post now:** it says images are read on the GPU in about 2 seconds. That MXFP4 profile moved to the CPU on 2026-12-23 (5 to 8 s for a 512px image).

**Caveats that change the conclusion**
- Perplexity is about 3% worse. No task-level quality test yet, images only in its separate vision profile.
- 31 to 42 is Mistral's own report, at max effort, on their own hosting. It does not measure this 3-bit file, and it is not comparable with the 3%.
- Vibe and Pi both fixed one small bug-fix task. That shows the setup works, not which harness is better.

**Still needed:** the author's OK on this brief, a thumbnail sketch, and in the first post a link plus the MTP correction.
