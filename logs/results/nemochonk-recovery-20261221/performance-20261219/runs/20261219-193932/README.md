> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/runs/20261219-193932/README.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Fix2 full bracket — real fetches, speed effect unresolved

Run `20261219-193932` · Engine SHA-256 `8f045fbe933cfe4659f6d90cfaf7d3b8154777573563af1056e47406d4c34c94` · Reference SHA-256 `035dbdf0aa47933b3da06ff63af0bbc070ce3ecdad4173ef097b84a75a6a82e4` · Governor `performance` · Router inactive.

All arms passed exact token checks (384 completion / 383 rated tokens, `finish=length`), 7/7 final-answer correctness, RAM guards, and output-correctness parity. Mechanism arms used `NC_HTTP_MISS_STATS=1`; every counted chat line satisfied `lookups = vram_hits + peer_hits + cpu_misses + gpu_fetches`. C/B used 2 GiB alloc pinning with an 8 GiB RAM floor and had 1/28 eligible layers. B had one-claim overlap and a 3.2 MiB transient pool.

## Decode and counters

| Arm | Mean t/s | Median t/s | Min RAM MiB | Lookups | CPU misses | GPU fetches | CPU / lookup | GPU / lookup |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ref_champ_a | 53.917 | 53.925 | 48,381 | — | — | — | — | — |
| cand_off | 51.973 | 52.457 | 47,020 | — | — | — | — | — |
| ref_champ_b | 52.906 | 53.335 | 47,164 | — | — | — | — | — |
| mech_a1 | 49.681 | 50.108 | 46,880 | 1,334,480 | 323,441 | 0 | 24.2372% | 0% |
| mech_c1 | 52.168 | 52.298 | 45,393 | 1,330,560 | 323,665 | 0 | 24.3255% | 0% |
| mech_b1 | 52.736 | 53.030 | 46,620 | 1,332,240 | 322,963 | 1,474 | 24.2421% | 0.1106% |
| mech_c2 | 50.487 | 52.922 | 45,321 | 1,324,680 | 315,247 | 0 | 23.7980% | 0% |
| mech_a2 | 52.004 | 51.480 | 48,304 | 1,325,800 | 330,451 | 0 | 24.9246% | 0% |

Each mechanism arm has 19 nonzero chat-counter lines and one zero-lookup startup health line. Raw totals are not directly paired because generated trajectories and lookup totals differ. Per-request receipts are in the engine logs.

## Paired per-probe deltas

| Comparison | Mean delta t/s | Median paired delta t/s | Median paired % | Direction |
|---|---:|---:|---:|---|
| cand_off − ref_champ_a | −1.944 | −1.946 | −3.63% | 2 up / 4 down |
| cand_off − ref_champ_b | −0.932 | −0.731 | −1.29% | 1 up / 5 down |
| ref_champ_b − ref_champ_a | −1.012 | −0.951 | −1.76% | 1 up / 5 down |
| C1 − A1 | +2.487 | +1.242 | +2.56% | 4 up / 2 down |
| C2 − A2 | −1.517 | +0.755 | +1.47% | 4 up / 2 down |
| B1 − C1 | +0.568 | +0.547 | +1.03% | 4 up / 2 down |
| B1 − C2 | +2.249 | +0.936 | +1.72% | 5 up / 1 down |
| A2 − A1 | +2.323 | +0.923 | +1.72% | 4 up / 2 down |
| C2 − C1 | −1.681 | −0.575 | −1.03% | 2 up / 4 down |

B−C2 has a +10.562 t/s outlier caused by C2's 38.254 t/s probe. Excluding that pair, the B−C2 mean is about +0.45 t/s. The other comparisons also contain large control-drift outliers.

## Verdict

- **The mechanism executed:** B recorded 1,474 GPU fetches with zero counter-invariant violations. This is not an inert-arm result.
- **A speed win is not established:** B−C medians are only +0.547 and +0.936 t/s, similar to observed A/A and C/C drift. Pin-only C−A changes sign between brackets. Default-off candidate speed is also within reference drift.
- The pre-fix bracket (`20261219-185349`) measured an overlap regression; this fix2 bracket measures a small positive delta. The sign is therefore **unresolved across runs**, not a validated improvement.
- A focused A/C/B/C/A repeat with 12 measured probes per arm was launched to resolve the sign before any MISS_MAX or pin-budget sweep.
- Default-off teacher-forced parity passed on this exact binary (`teacher-forced/default-20261219-193636/`). Mechanism teacher-forced parity, mandatory quality gate, and promotion-only review items R1/R2 remain open. No serving promotion is authorized.
