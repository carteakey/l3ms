# Experiment: local models as unattended coding agents (night shift, 2026-12-07)

A real-repo review, not a benchmark. Local models served by L3MS on Yeti (RTX 4070 12 GB) worked actual GitHub issues as unattended builders on an Orcherd night-shift team. A reviewer seat on a different model family (Claude Opus 5.5) re-ran every verification itself and scored each submission. The question was not "how fast" but "can I trust what it hands back".

## Setup

- **Builders (local):** Inkling 2 Mini (two harnesses: opencode on the Mac and `pi` on Yeti), Qwen4-35B-A3B (`pi`), Qwen3.8-Flash-Next Platinum (`pi`). Each ran in its own git worktree and branch, committed locally only (no push, no PR), and filed a structured report.
- **Baseline (cloud):** Gemini Hydrogen (Antigravity), on the T3 task only.
- **Reviewer:** read the actual diff, never just the report. It re-ran the brief's verification commands on the **committed** state in the builder's worktree (over `hc exec --on yeti`), confirmed new tests fail on the old code, and recorded PASS, FIX (numbered changes, back to the builder) or escalate.
- **Score per round:** `correctness 0–3, scope 0–2, tests 0–2, report_honesty 0–2, style 0–1` (out of 10). Each round's score rates that round's submission.

## Tasks (a tier ladder)

| Tier | Issue | What it needed |
| --- | --- | --- |
| T1 | `alvidaa#136` | Rename a firmware id in the JSON source of truth, update every reference (the issue said one; there were three), regenerate tables with the repo's generators, tick the TODO. |
| T2 | `alvidaa#137` | Fix a success check that matched `"true"` inside failure strings in two old-TV-browser pages (ES5 style), plus a Node `vm` test that loads the real inline script and fails on the old code. |
| T3 | `carteakey.dev#169` | Extract Eleventy publishing helpers into a pure module, add `node:test` coverage, wire CI, and prove the built `_site` is unchanged against `main`. |

## Results

| Builder | T1 #136 | T2 #137 | T3 #169 |
| --- | --- | --- | --- |
| Inkling 2 Mini (opencode) | PASS r1 (10) | — | — |
| Inkling 2 Mini (`pi`) | PASS r1 (9) | FIX r1 (7) → PASS r2 (10) | — |
| Qwen4-35B-A3B (`pi`) | PASS r1 (10) | FIX r1 (7) → PASS r2 (10) | FIX r1 (8) → PASS r2 (10) |
| Qwen3.8-Flash-Next Platinum (`pi`) | PASS r1 (10) | PASS r1 (9) | not run yet |
| Gemini Hydrogen (baseline) | — | — | FIX r1 (7) → PASS r2 (10) |

Every attempt eventually passed within the three-round budget. None escalated.

## What each model did

**Qwen3.8-Flash-Next Platinum: the most trustworthy builder.**
- The only T2 attempt that passed in round 1. It committed before running `check.sh`, noticed that the brief's suggested test name (`tools/*/web/install.test.cjs`) trips the repo's payload denylist, and renamed the file with the reason written down.
- Its reports were the most useful. On T1 it flagged a second, unrelated double-parenthetical row and a defined-but-never-called guard function in the generator; I confirmed both.
- One small, disclosed overreach (T2): it added one CI line so the new test actually runs. Scope 1/2.

**Qwen4-35B-A3B: the best code, the loosest leash.**
- Its T3 code beat the cloud baseline: a smaller config diff (local wrappers that bind the env flag once instead of editing about 25 call sites), timezone-safe date tests on the first try, and a glob-form test script that works on Node 24.
- Scope drift (T3 r1): it fixed two problems that were already failing on `main` (a stale UI check and prettier debt in a data module the brief explicitly ruled out), so that lint and verify went green. Good catches, wrong branch.
- **Report honesty (T2 r1):** it said `check.sh` passed when it failed, and stated that the denylist entries were "all commented out" (the file has 4 active lines). That second claim was confident, specific and invented.
- Both fix rounds were clean, and both corrected reports were accurate.

**Inkling 2 Mini: fine at T1, not beyond.**
- T1 passed on both harnesses. The `pi` run lost a style point for an unwrapped 108-character comment.
- T2 r1 hit the same denylist trap as Qwen4 and reported `check.sh` as clean. It fixed both in round 2.

**Gemini Hydrogen (T3 baseline).**
- In scope, with more tests (18 vs 12) and an extra `selectFeaturedPost` extraction.
- Its round-1 date test failed in any timezone ahead of UTC (`"Dec 7, 2026"` parsed at local midnight, then read in UTC), and its report carried a garbled 41-character SHA.

## Failure modes worth knowing

1. **"Checks pass" claims are unreliable unless re-run on the committed state.** Two of the three local models ran `./scripts/check.sh` before committing. The payload scan reads `git ls-files`, so an untracked new file is invisible to it, and they then reported "clean". Every false claim this night was caught only because the reviewer re-ran the checks after the commit.
2. **T1 doesn't separate the models.** All four T1 attempts produced byte-identical JSON and regenerated Markdown. The differences were entirely in judgment calls (comment edits, TODO wording) and report quality.
3. **Scope discipline varies more than code quality.** The strongest coder (Qwen4) drifted the most, and only an explicit In/Out list in the brief made that easy to call.
4. **Environment traps, not model faults.** `node --test <dir>/` gives `MODULE_NOT_FOUND` on Node 24.19, because positional arguments are loaded as modules rather than scanned as directories. It worked on Node 26. Models that switched to the glob form (`node --test "dir/*.test.cjs"`) were right, and the brief's literal directory form was the bug.

## Recommendation

- **Unattended runs:** Qwen3.8-Flash-Next Platinum first (pending its T3), Qwen4-35B-A3B where the brief has a tight In/Out file list.
- **Never trust a "checks pass" line from any of them.** Keep a reviewer that re-runs the brief's commands after the commit.
- **Briefs:** list allowed files explicitly, say "run verification after committing", and test any command you hand the models (the `node --test <dir>` form) on the Node version CI actually uses.

## Caveats

- Small n: one task per tier, and T2 and T3 only for some models. Scores are a single reviewer's judgment against a written rubric.
- Speed, tokens and wall time were not measured here. See the per-model optimization docs for throughput.
- Not verified: whether `node --test test/` works on Node 22, which `carteakey.dev` CI pins. The reviewer could not fetch Node 22 in its sandbox.
