# Decision cascade: filtering a feed with local decision models

Snapshot date: 2026-12-16. Companion to [Decision Models](decision-models.md)
(model reference, latency, leaderboard) and
[Native decision models CLI](decision-models-cli.md) (routing and keyboard form).

A feed filter is a different workload from an API decision call: it runs per post,
continuously, forever, on data you would rather not hand to a third party. That
shape wants a cascade rather than one model, and it wants the cheap rungs local.

```
every post
  │
  ├─ Clef-Flash 9B (local GPU)    p ≥ 0.70 hide / p ≤ 0.25 keep     ~146 ms, $0
  │        └─ 0.25 < p < 0.70 → escalate
  ├─ escalation arm (cloud or d3-27b)                              only the ambiguous band
  └─ liquid-d1-2b (local CPU)   backfill / offline sweep only        ~5 s/post, 0 MiB VRAM
```

`p` is always **probability the post matches the user's phrase**, so high `p` means
hide. Getting that direction backwards is the easy mistake; `isAmbiguous()` and the
thresholds in the fork are written so a post is hidden when any phrase clears the
cut.

## The thresholds, and why the cut is 0.70

`p ≥ 0.70` hide, `p ≤ 0.25` keep, the gap escalates. The band exists because of
one measured case: a genuine post that *analyses* a meme format ("this meme format
is a good example of Gricean implicature") scores **0.686** on a question about
memes. A 0.50 cut hides it, and one false positive on your own writing is enough
to stop trusting the filter. A 0.70 cut keeps it.

Measured on Clef-Flash Q4_K_M, 2026-12-16, `vendor/llama.cpp-master` `b13300`,
standalone `:8099` and through the router on `:8080` (identical probabilities):

| arm | hide cut | bait caught | genuine kept | verdict |
|---|---|---|---|---|
| bare label prompt | 0.70 | 1/5 | 4/4 | **useless** |
| definition prompt | 0.70 | 5/5 | 4/4 | shipped |

## The prompt is the model

A decision model is calibrated against the criterion it is given. A bare category
label carries no criterion, and Clef-Flash does not paper over that the way a chat
model does. Four templates for the same phrase over five bait posts and four
genuine ones, all scored in one joint pass:

| template | bait min | genuine max | gap | analysis-of-meme |
|---|---|---|---|---|
| `Is this post an example of "engagement bait"?` | 0.198 | 0.034 | **+0.164** | 0.012 |
| phrase + one definition sentence | 0.812 | 0.031 | +0.781 | 0.455 |
| phrase + a concrete list | **0.915** | 0.030 | **+0.885** | 0.489 |
| the long judge prompt verbatim | 0.919 | 0.034 | +0.885 | 0.710 |

The bare form would have made the whole filter a no-op while looking like it
worked (it returns confident numbers, just useless ones). `phrase + a concrete
list` is what ships: it matches the judge prompt's separation, keeps the user's
own phrase so per-phrase attribution still works, and is *safer* on the
analysis-of-meme case (0.489 vs 0.710).

`buildQuestionInstruction()` in the fork (`Bouncer/src/background/systemone.ts`)
implements three paths: a phrase already shaped like a definition is used verbatim,
a known label gets a curated definition, and an unknown label gets an
instance-versus-discussion frame that is not yet measured.

## Joint scoring shifts the numbers

Clef-Flash scores every question in one batch, so an answer can depend on which
other questions ride along. The same judge prompt scored **0.750** in a
three-question request and **0.919** in a four-question request, on the same post.
Consequence: thresholds tuned against one phrase list drift when phrases are added
or removed. Re-run the probe after changing the list rather than trusting a cut
that was calibrated against a different rubric.

## Measured latency and cost

Clef-Flash, 3 questions in one pass, text only:

| figure | value |
|---|---|
| wall per post, standalone | 128 ms |
| wall per post, through router | 146 ms |
| input tokens per post | ~420 |
| determinism (3 runs, same post) | 0.9071 / 0.9071 / 0.9071 |
| rubric 1 → 8 questions | 239 → 855 tokens, 64 → 209 ms |

One batch with one copy of the post: 8 questions cost 855 tokens, not 8 × 239.
That is the structural advantage over `vllm-d3-flash`, which runs a separate
forward pass per question.

## Hardware reality on a 12 GB card

All GPU decision profiles bind `0.0.0.0:8089` and are mutually exclusive with the
resident LLM, so a live feed filter on Clef-Flash evicts `qwen4-35b-a3b` on every
scroll. Verified co-residency for the zero-VRAM rung:

| model | VRAM delta with Clef resident | load | 3 questions |
|---|---|---|---|
| `liquid-d1-2b` (CPU E-cores 12-15) | **0 MiB** | 2.3 s | **5.0 s/post** |

So `liquid-d1-2b` never evicts anything, which makes it the right rung for a
backfill sweep over an archive, and the wrong rung for a live filter: it is
~34x slower per post than Clef.

## Same-scale comparison of what we serve

Jev Decision Index (`balanced_skill` / ECE), `data/index.json` generated
2026-12-12 (jev-1.14.0, 383 models, 42 benchmarks):

| engine | board id | skill | ECE | acc | median |
|---|---|---|---|---|---|
| `vllm-d3-ultra` (no GGUF) | `vllm-sr-d3-ultra` | 70.18 | 0.067 | 0.809 | 200 ms |
| **`vllm-d3-27b`** (our 27B) | `vllm-sr-d3-v310` | **67.15** | 0.043 | 0.777 | 97 ms |
| `clef-2` (not downloaded, 30.7 GiB) | `clef-2` | 61.73 | 0.032 | **0.855** | 328 ms |
| hosted Jev 1.13 | `jev-1.13.0` | 59.22 | 0.078 | 0.738 | 524 ms |
| **`vllm-d3-flash`** | `vllm-sr-d3-flash` | 54.27 | 0.056 | 0.737 | 54 ms |
| `onejev1.6-9b` (no GGUF) | `onejev1.6-9b` | 53.05 | **0.022** | 0.789 | 42 ms |
| **`cloudflare-clef-flash`** | `clef-flash` | 44.43 | 0.025 | 0.756 | 53 ms |
| **`liquid-d1-2b`** | `d1-2b` | 34.39 | **0.012** | 0.719 | 95 ms |

Two things worth noting next to the tier list above. Our 27B is **not** the best
d3: `vllm-sr/d3-ultra` scores 70.18 and no decision-type GGUF exists for it. And
`onejev1.6-9b` is better calibrated than `clef-flash` at the same size with
higher accuracy and lower latency, but `ggml-org/onejev-1.6-9b-GGUF` does not
exist yet. Recheck both before the next engine refresh.

## Don't compare across decision indexes

Three boards are in circulation and they do not share a scale or a model set:

| board | scale top | our models on it | Gemini Decision 2 |
|---|---|---|---|
| Artificial Analysis Decision Index v2.1 | ~79 | not benchmarked | 79, ties #1 |
| Decision Bench | ~95% acc | not benchmarked | 94.6%, #3 of 60 |
| Jev Decision Index (this repo's numbers) | 74.78 | yes | **no entry** |

Gemini Decision 2 (announced 2026-12-15) has no entry in the index our tables come
from, so `79` cannot be subtracted from `67.15`. Any comparison across those rows
is subtracting different units. It does have no `gemini-decision` route on
OpenRouter at time of writing, so treat the numbers as vendor-reported until an
independent run appears.

## Third rung: cloud, for the ambiguous band only

Gemini Decision 2 pricing is $0.10 per 1M input tokens with no output charge, and a
decision call has no output at all. Against our measured ~420 tokens per post:

| volume | tokens/month | cost |
|---|---|---|
| 1k posts/day, text | 12.6M | $1.26 |
| 1k posts/day, with one image (~1,150 tok) | 47M | $4.71 |
| 10k posts/day, text | 126M | $12.60 |

At the ~10-20% escalation rate the cascade implies, that is cents per month. What
it buys is native audio, video and PDF input, which nothing in the local stack has
(`d1-omni-600m` is the only audio-input decision model and it scores 11.75). What
it costs is privacy: the escalation rung sees the posts the local model could not
settle, on a feed filter whose whole point is local processing. Keep it opt-in.

## What the fork changes

Bouncer's backend contract is `src/background/pipeline.ts:1084`: `buildAPIMessages()`
→ `callDirectAPI()` → `parseAPIResponse()`. The decision path replaces only the
middle call:

| file | change |
|---|---|
| `Bouncer/src/background/systemone.ts` | new: request builder, threshold logic, `callSystemOneAPI()` |
| `Bouncer/src/background/pipeline.ts` | one import, one `else if (apiName === 'systemone')` branch |
| `Bouncer/src/shared/models.ts` | display name, base URL, four predefined local models |
| `Bouncer/tests/background/systemone.test.ts` | new: 19 cases |

Nothing downstream moves: cache, thresholds, phrase removal, adapters and UI all
keep working, because the provider returns the same `DetectorResult`. `matches` is
complete rather than `null`, so the phrase-removal flow can skip re-evaluation.
Select a model with `apiName:modelName` (`systemone:cloudflare-clef-flash`).

## Open work

- **Labeled feed sample.** Every number here comes from posts written to be
  unambiguous. Accuracy on a real timeline, and the false-positive rate that
  actually decides whether this is usable, are unmeasured.
- **Vision.** Implemented in the fork: post images are fetched, downscaled to a
  512 px JPEG at q0.7, sent as data URLs, capped at three per post, and dropped
  from the tail if the total would breach the native 1 MiB input cap. A 512 px
  image costs `93 -> 351` input tokens. What is still unmeasured is whether the
  image actually changes the verdict on real meme and clip posts, which needs
  labelled media. This remains the largest quality gap for this workload.
- **Escalation rung.** Implemented in the fork: when the local pass leaves a
  phrase in the band, only those phrases are re-scored by a second
  `/v1/systemone` arm (`SystemOneEscalation`), and an arm failure falls back to
  the first pass rather than dropping the post. Merging takes the union of the
  two `matches` arrays. What is missing is a *source* for the arm config: it is a
  parameter today, with no settings field or popup control behind it, and the
  hosted arm stays unwired until its request schema is verified rather than
  guessed.
- **Popup provider gate.** Fixed in the fork: the dropdown gated every provider on
  `authenticatedApis[api]`, which only seeded cloud keys, and the reset guard then
  reverted an unreachable selection to the default on every popup open. A loopback
  router now counts as always available and appears in the model list. Not verified
  by hand in a browser.
- **Threshold drift.** Re-run the probe whenever the phrase list changes (see
  joint-scoring above).
- **Fork provenance.** The prototype lives in a local clone of `imbue-ai/bouncer`;
  it is not pushed anywhere and has no tracker issue yet. Base alternatives,
  licences and the Safari constraint are recorded in
  [Choosing a base for a feed filter](feed-filter-bases.md).
