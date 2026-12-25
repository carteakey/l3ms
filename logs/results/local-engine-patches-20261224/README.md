# Our llama.cpp engine changes, saved 2026-12-24

These trees in `vendor/` have changes that were on no remote, and there is no llama.cpp fork to hold them.
Each patch is everything on top of the base commit, including upstream PRs that were open at the time. Tested: base + patch gives exactly the tree in `vendor/`.

| Patch | Base (ggml-org/llama.cpp) | Used by |
|---|---|---|
| `llama.cpp-exp-stack-v2.patch` | `526c43b8f7dfea9032e9f35e7a1be9183ca7cc20` (b11242) | `qwen38_mtp_server` |
| `llama.cpp-exp-latest.patch` | `d1044bc82712fbf08996080bef6298b24a27e9c7` (b12088) | `qwen38_exp_server` |
| `llama.cpp-inkling2-lean.patch` | `f5e6915c28f10330885fcb9243a93ae98d3115ab` (b12651) | `inkling2_server` |
| `inkling2-elastic-prefill-own-commit.patch` | part of the one above | our own commit `5b586c66e` alone, to read it |

Rebuild: `git checkout BASE && git apply PATCH`.
