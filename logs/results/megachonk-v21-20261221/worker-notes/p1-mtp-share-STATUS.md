# P1a: MTP draft borrows target token_embd + output

Commit `41be817` on `v21/p1-mtp-weight-share`; patch `0001-spec-opt-in-NemoChonk-MTP-draft-borrows-the-target-t.patch`
(10 files, +114). Opt-in `LLAMA_MTP_SHARE_TARGET_WEIGHTS=1`, default off.

## What it does
- `llama_model_params::share_weights_from`. The loader returns the target's `ggml_tensor` for
  `token_embd.weight` / `output.weight` when shape and buffer type match; else warns and loads the draft copy.
  A CPU_Mapped target tensor counts as CPU (without this, mmap loads never shared).
- NemoChonk only (both models). Also refused: vocab/n_embd mismatch, tensor split, weight scales,
  Hadamard target, a no_alloc target for a real draft.
- `--moe-cache-fit` and `--fit` measure the draft against a no_alloc load of the target.

## Lifetime
The draft's ggml contexts and `ctxs_bufs` never contain the borrowed tensors, so `~llama_model` cannot free
them, and it does not dereference them. Model free order is safe either way (tested). Decoding the draft after
the target is freed is not valid, the same rule `ctx_other` already imposes. Server order: `destroy()` resets
`spec_init` (draft) before `llama_init` (target); member declaration order agrees.

## Init order (server-context.cpp load_model)
1. `common_init_from_params`: `common_moe_cache_fit` (no_alloc measurements, no live tensors) picks the cache
   size, then the target and its context load and allocate the cache.
2. `common_speculative_init_from_params(params_dft, model_tgt, ctx_tgt)` loads the draft.
So the cache is sized before the draft exists; only the fit measurement can credit the saving. Fixed as above.

## Provenance (CPU, 6000 sampled rows of the 262144, token ids < 150000)
Target: token_embd and output are both **Q8_0, 816 MiB** (draft: Q4_K 432, Q3_K 330).
Dequantised draft vs target: token_embd median row cosine 0.9974 (rel. error 7.2%), output 0.9885 (15.3%),
norm ratios 1.000 / 1.006. Unrelated control rows: cosine ~0.003-0.014. The draft tensors are requantisations
of the target's, so sharing is valid. Draft logits (and acceptance) will change.
MTP graph (`build_mtp`) ends in its own `blk.40.nextn.shared_head_norm`; `output_norm` is never used by the draft.

## The 223-slot loss closes exactly (from the fit log lines)
`nodraft_ref` 3774 MiB / 1181 slots vs `mtp_strict_n2_p85` 3059 / 958 = 715 MiB = 223 slots (3.19 MiB each).

| Part | MiB | ~slots | Reducible |
|---|---:|---:|---|
| draft output.weight | 330 | 103 | yes, this patch |
| draft dense layer | 51 | 16 | no (exps already on CPU) |
| `-fitt` 640 instead of 512 (sweep script, not MTP code) | 128 | 40 | yes: a flag; arms used 512/640/768, so they are confounded |
| draft KV, f16 K+V | 128 | 40 | `-ctkd q8_0 -ctvd q8_0` -> ~64 (acceptance unmeasured) |
| draft indexer KV, f16 | 32 | 10 | q8_0 -> ~16 if `-ctkd` covers it (check the log) |
| target rollback RS (75.39 - 30.19) | 45 | 14 | stride / rs-seq; 114 MiB in the n4 arms |

Not in the fit but in VRAM: `h_nextn` device buffer 48 MiB (n_embd x n_batch; `-b 2048` halves it).
With 512 margin, nodraft ended with 334 MiB free and n2 (640) with 388, so keep an eye on headroom.

**Projected (arithmetic, not measured):** shared, `-fitt 640`: ~1061 slots; `-fitt 512`: ~1101; no-draft 1181.

## Spec / audit claims that are wrong
- "-762 MiB VRAM": draft token_embd was already on CPU. VRAM saving is 330 MiB; host saving is up to
  432 MiB of file-backed page cache (reclaimable, not committed RAM).
- `LLAMA_DRAFT_HEAD_ROWS` saves no memory: it is a `ggml_view_2d`, the whole output tensor stays loaded.

## LLAMA_DRAFT_HEAD_ROWS with sharing
The view is taken on the target's tensor; it reduces compute only. CPU test with 1024 of 2048 rows passes
(first 1024 logits compared). Not tried on CUDA; the two earlier HEAD_ROWS=32768 arms crashed in CUDA graph
capture (cause not investigated).

## Risks
- The draft head now multiplies by Q8_0 (816 MiB read per forward, was 330). From bandwidth arithmetic this
  could add about 1 ms to a 4.1 ms draft step. Unmeasured; it may cancel the slot gain.
- Draft on another device (`-ngld 0`): output is not shared (token_embd still is). Expected.
- `--fit on` that moved the target output off the GPU would make the credit wrong (not tested).
- Compatibility check does not compare token strings, only vocab size.

## Commands run
- `heavy.sh cmake -S src -B build-cpu ... -DGGML_CUDA=OFF` (+ TESTS/EXAMPLES/UI off) and
  `heavy.sh cmake --build build-cpu --target llama-server -j 2`: exit 0.
- `python3 -I test/gen.py src/gguf-py test/` then `test/test-mtp-share test/` (tiny NemoChonk pair):
  11/11, and 11/11 with `LLAMA_DRAFT_HEAD_ROWS=1024`, under `MALLOC_CHECK_=3 MALLOC_PERTURB_=165`.
  Covers bit-identical logits, mmap on/off, both free orders, vocab fallback, no_alloc.
- `test/test-wiring test/` with env unset / 0 / 1: shares only with 1.
- `git apply --cached --check` on a b6a31fc index: applies.

## Not run
CUDA build, any GPU or real-model run, the fit functions themselves (they need a GPU), ASan/valgrind,
the buffer-type mismatch fallback, the repo test suite.

## GPU A/B for the coordinator
Base command: the one in `../../replay-20261221/run-mtp-12gb-sweep.py`, all arms `--moe-cache-fit -fitt 640`.
MTP args: `-md <mtp> --spec-type draft-mtp --spec-draft-n-max 2 --spec-rs-seq-max 8
-otd 'token_embd\.weight=CPU,ffn_.*_exps=CPU'`, env `LLAMA_CHONK_ROLLBACK_STRIDE=8
LLAMA_SPEC_MTP_KEEP_P=0.85 LLAMA_SPEC_MTP_MIN_DEPTH=0` (the script that ran n2 was not found; check against its log).
- A: no draft. B: MTP. C: MTP + `LLAMA_MTP_SHARE_TARGET_WEIGHTS=1`. D: C at `-fitt 512`. E: D + `-ctkd q8_0 -ctvd q8_0`
  (compare D with a no-draft run at 512).
- Confirm in C's log: `sharing output.weight ... (q8_0, 816.00 MiB in CUDA0)`, `sharing token_embd.weight ...
  CPU_Mapped`, fit line `model` ~4430 (B: 4760), slots up by ~100.
- Record t/s, acceptance per position, draft ms, slots, hit rate, peak VRAM.
- Quality: the draft only proposes, the target verifies. Run greedy B vs C on the same prompts and compare
  text with A; `bench-models/nemochonk-kld.sh` does not exercise the draft and no MTP logit KLD harness was run.
