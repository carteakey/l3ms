# Live deployed 128K verification

Verified on Yeti after promoting `carteakey/megachonk@76a8362` and copying the repo YAML into the systemd effective root, `~/services/l3ms/llama-swap.yaml`.

## Router and load policy

- `llama-swap.service` is `active`; `maintenance/l3ms-ctl.sh health` returns `OK`.
- Repo and deployed YAML SHA-256 both equal `cb53b92be14b187aeacc76ea6f2595d8343864a8fdd79eb072f8453c04e58390`.
- The previous deployed YAML is preserved at `.local/backups/llama-swap.yaml.bak-20261221-181045-deployed`.
- Journal confirms forced partial pinning even with high MemAvailable: `cap=24`, `allocated 24/24 requested MoE layers (39168.0 MiB) in CUDA_Host`, with 4 layers left on mmap.
- Journal confirms `n_ctx = 131072`, `n_batch = 4096`, and `n_ubatch = 512`.
- The 128K context leaves 1,238 pinned-host slots plus 205 mmap slots in the live MoE cache; this is lower than the old 6K cache and is expected from the larger KV/context allocation.
- The ordinary smoke returned `{"model": "nemochonk-95b-a7b", "content": "OK", "has_reasoning": true}`.

See `journal-excerpt.log` and `smoke.log`.

## Live request above the old rejection point

The old live profile rejected 21,112 tokens against its 6,144-token context. The promoted profile accepted a prompt that tokenized to 21,999 tokens and was reported as 22,000 prompt tokens by chat usage.

| Arm | Cache | Result | Prefill | Decode | Min MemAvailable | Peak VRAM |
|---|---|---|---:|---:|---:|---:|
| Fresh 22K, 64-token budget | 14 cached tokens | HTTP 200; all output landed in reasoning, so final content was empty | 306.33 t/s | 39.69 t/s | 13,784 MiB | 11,367 MiB |
| Same prompt, 192-token budget | 21,996 cached tokens | Exact needle appeared in reasoning; final content still empty | cached | 45.81 t/s | 13,846 MiB | 11,389 MiB |
| Same prompt, 256-token budget | 21,996 cached tokens | **PASS: final content was exactly `ZEBRA-7241`** | cached | 44.12 t/s | 13,754 MiB | 11,389 MiB |

Use the fresh 64-token arm for cold-prefill/decode evidence and the cached 256-token arm for exact final-content retrieval. Do not use the cached arms' small four-token prefill timing as a cold-prefill measurement. No sampling overrides or greedy-argmax environment flags were used.

The 64/192-token reasoning-budget misses are preserved rather than hidden. They are not context-size rejections; the journal and HTTP responses show the full 22K prompt was accepted and evaluated.

## Scope

- Main text profile: 128K, verified live as above.
- Vision profile: unchanged at 6K with ubatch 4096 and no forced-pin override.
- 256K and above: not qualified.
- The separate isolated fresh 129,999-token retrieval and its 10,266 MiB minimum-RAM result remain in the parent receipt's `long-context/` evidence.
