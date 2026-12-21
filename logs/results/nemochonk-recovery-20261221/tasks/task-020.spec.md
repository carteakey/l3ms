> Sanitized archive of `.local/nemochonk-recovery/tasks/task-020.spec.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Seat nemo-review, wave 8: audit the two results this window produced (CPU-only, no GPU)

Repo: <L3MS_ROOT>. Read-only on the GPU: never launch a model. Your job is to try to
falsify two claims before they reach the docs, the post, or adastrata.

## Claim 1 - the WY threshold A/B (`STRATA_NC_GDP_WY_MIN_T`)

Evidence: `logs/results/nemochonk-20261218/sweep/prefill-ab/ab-wy/` (9 logs, `run-wy.sh`) and
Measurement 7 in `logs/results/nemochonk-20261218/sweep/prefill-ab/README.md`. Claimed: disabling the
chunked WY prefill kernel (env 99999, register warp scan) costs 7.9% at pp512 and 5.9% at pp2048 on
chunk 512, is noisier, and the `=512` arm is a valid plumbing control.

Recompute it yourself from the logs. Check specifically:
  - warm-pass extraction (pass 2 and 3 only; the first pass of every arm is cold and must be excluded),
  - whether the three control arms scatter more than the claimed effect (per-arm means, not just the
    pooled mean and sd); the claimed delta must survive dropping either control,
  - that `plumb` really is a control by construction (every step at chunk 512 is exactly 512 tokens),
  - any confound you can find in `run-wy.sh` (env order, the shared GPU lock, the profile rewrite).

## Claim 2 - the quality gate

Evidence: `logs/results/nemochonk-kld-20261218-omni4pre*/` (kld.jsonl rows, harness.txt, tokens.txt,
ref logs; 2-chunk rows A/B/rawconv0 plus the first default-profile row, and the 8-chunk run
`-omni4pre8` if it has finished). Claimed: candidate top-1 agreement 93.4-93.8% at 1,022 positions
against llama.cpp f16; same-config discordance band is 31/1,022 positions; disabling the GPU raw->OCP
converter (`rawconv0`) is inside that band at p=0.50; the earlier row that looked 1.17pp worse was
profile drift, not the engine.

Reproduce the numbers, including the McNemar pairs with
`python3 bench-models/qwen4-strata-kld.py mcnemar <rowA> <rowB>`, and state plainly:
  - is 93.4% a pass, a fail, or unjudgeable given there is no candidate KLD, and what the gate's own
    README says the acceptance rule is,
  - does anything in this window justify promoting an engine to serving? (expected answer: no, unless
    you find a row that contradicts it)
  - the exchangeability question: A, B and rawconv0 differ only by cache state and one switch, but
    each arm rewrites `--expert-profile`. Argue whether freezing one master profile (as A/B/rawconv0
    did) is enough, or whether the 2-chunk screen is itself insufficient.

## Deliverables

`/tmp/<WORK_DIR>/wave8/nemo-review.result`: a verdict per claim (confirmed / overstated /
refuted), the numbers you computed with the shell commands you used, and a list of anything in
README Measurement 7 or the gate rows that should be corrected before publication. Do not edit the
README yourself.

