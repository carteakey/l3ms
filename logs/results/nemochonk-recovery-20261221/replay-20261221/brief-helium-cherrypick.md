> Sanitized archive of `.local/nemochonk-recovery/replay-20261221/brief-helium-cherrypick.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Task: Fetch & Prepare Upstream `ggml-org/llama.cpp` CUDA/NemoChonk Cherry-Picks for `chonk.cpp v1.2.2`

You are a Helium worker (`--model gemini-helium-high`) in `<L3MS_ROOT>`.

## Goal
Fetch the exact upstream `ggml-org/llama.cpp` `master` commits merged after `e5d71b5` that improve RTX 4070 (`sm_89`) NemoChonk inference, and produce clean, isolated patches verified via `patch --dry-run -p1` against `.local/nemochonk-recovery/replay-20261221/llama` (`chonk.cpp v1.2.2`) so the supervisor can stack them cleanly alongside `tiny.patch` (`#35314`) and `partial-pin-split-group.patch`.

## Target Upstream Commits (fetch via `gh api` or `curl` from `https://github.com/ggml-org/llama.cpp/commit/<sha>.patch`)
1. `fc811bad` — `CUDA: few-row MMQ for MXFP4 (#34768)`
2. `d2413cef` — `CUDA: group the Q heads for the indexed bias in the mma FA kernel on Turing and newer (#33995)`
3. `f8de6578` — `CUDA: add __launch_bounds__ to rms_norm_f32 (#34667)`
4. `67c5ad3d` — `models : enable NemoChonk recurrent rollback (#35206)`
5. `cf11ccf4` — `Add MoE Cache Warmup (#35301)` (inspect carefully vs `replay-20261221/llama/src/llama-moe-cache.cpp` — if it conflicts heavily with `v1.2.2` MoE cache or already exists in `v1.2.2`, document cleanly and adapt or mark separate!)
6. `d106dbe7` — `server : allocate VRAM for mmproj with --moe-cache-fit and --fit off (#35356)` (check if clean or already in `v1.2.2`)

Also note: check `223a76a1` (`#35314` `mm-small-k`) is already saved at `.local/nemochonk-recovery/replay-20261221/tiny.patch` — verify whether `#34768` (`mmq-few` / `mm.cu`) overlaps with `tiny.patch`'s `mm.cu` hunk! If so, produce an adapted patch that applies cleanly **after** `tiny.patch`!

## Deliverables (ONLY under `.local/nemochonk-recovery/replay-20261221/llama-cherrypicks/`)
1. Raw downloaded patches (`raw/*.patch`).
2. Clean, ordered, verified patches (`01-*.patch`, `02-*.patch`, ...) that apply cleanly with `patch --dry-run -p1` on top of `.local/nemochonk-recovery/replay-20261221/llama` + `tiny.patch` (test the combined dry-run on a temporary copy in `/tmp/` and clean `/tmp/` afterward — NEVER touch `.local/nemochonk-recovery/replay-20261221/llama`!).
3. `README.md` with:
   - Exact table of each commit: SHA, PR #, what it optimizes on RTX 4070 `sm_89` NemoChonk, apply status (clean / adapted / skipped-with-reason), and any interaction with `tiny.patch` or `chonk.cpp v1.2.2`.
   - Exact apply order command.

## Strict Guardrails
- Do NOT edit `.local/nemochonk-recovery/replay-20261221/llama`, `vendor/`, or any tracked repo file. Write ONLY under `.local/nemochonk-recovery/replay-20261221/llama-cherrypicks/`.
- Do NOT run builds, GPU workloads, services, commits, or subagents.
- When complete, write a compact factual report to `.local/nemochonk-recovery/replay-20261221/llama-cherrypicks/status.md` and run `orcherd done --result-file .local/nemochonk-recovery/replay-20261221/llama-cherrypicks/status.md`, then end your turn.
