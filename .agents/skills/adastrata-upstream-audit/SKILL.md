---
name: adastrata-upstream-audit
description: Sync PolyStrata and Strata upstream tracking refs in carteakey/adastrata, compare against pinned component baselines, flag overlapping fork patches, prioritize Ada sm_89 candidate ports, and triage local fixes for upstream PRs/issues. Use when asked what changed upstream in Strata or PolyStrata, whether a fork patch can be retired, which upstream commits or switches are worth testing on the RTX 4070, or what local patches are ready to post upstream.
---

# adastrata Upstream Audit

Interpret upstream changes in both [`simplexai-labs/PolyStrata`](https://github.com/simplexai-labs/PolyStrata) (`upstream/main`) and [`Niko1221/Strata`](https://github.com/Niko1221/Strata) (`strata-upstream/main`) against the pinned component baselines in `carteakey/adastrata`, and produce a ranked shortlist for `adastrata-cherry-pick` or `strata-tuning`.

Single sources of truth:
- Pinned baselines & remotes: `vendor/adastrata-integration/tools/upstream-baselines.json`
- Fork patch inventory & limits: `vendor/adastrata-integration/docs/ADA_FIXES.md`
- Maintenance workflow & roadmap: `vendor/adastrata-integration/docs/ADA_MAINTENANCE.md`
- Live tier lineage: [`docs/engine-map.md`](../../../docs/engine-map.md)
- Already-evaluated runtime switches: [`docs/strata-tuning-matrix.md`](../../../docs/strata-tuning-matrix.md)

## Workflow

### Step 1: Sync Both Local Tracking Refs

```bash
A=vendor/adastrata-integration
"$A/tools/sync-upstream.sh"
```

Pass `--no-fetch` for an offline check against the last fetched refs. Confirm the working tree, `polystrata-lean`, and GitHub branches remain untouched, and record the exact fetched tip SHAs and commit counts ahead for both `upstream/main` and `strata-upstream/main`.

**Done when:** Both tracking refs are current and exact baseline -> tip SHAs are recorded.

### Step 2: Check Fork Patch Coverage and Overlap

```bash
"$A/tools/check-patches.sh"
```

Inspect every row against `vendor/adastrata-integration/docs/ADA_FIXES.md`:
- **`local_status == MISSING`**: stop and investigate immediately — an expected fork patch disappeared from `HEAD`.
- **`upstream_status == possible-replacement` or `verify-overlap`**: inspect the upstream diff in that file (`git -C "$A" diff <baseline>..<ref> -- <path>`). Treat static matches as review hints only: **never mark a patch retired without a clean upstream build and actual boot/probe/cancellation verification** (remember Strata `v0.2.32` added `ple_gguf_table_only()` without calling it inside `validate_split()`).
- Check paired control dependencies separately: `dc2dbe2d1` (`[IMG]` tool-result marker in the `ncx` Python control) lives outside C++/CUDA source.

**Done when:** Every fork patch in `ADA_FIXES.md` is accounted for (`keep`, `boot-verify overlap`, or `missing-regression`).

### Step 3: Filter and Rank Candidate Commits and New Switches

```bash
"$A/tools/audit-upstream.sh" --limit 30
# Focus on one upstream or export structured JSON:
"$A/tools/audit-upstream.sh" --source polystrata --limit 25
"$A/tools/audit-upstream.sh" --source strata --limit 25
```

Triage the ranked table using the RTX 4070 `sm_89` criteria:
1. **Compare each component against its own baseline** (`3649b66fa` in `upstream/main` for `strata`/`strata-poly`; `464a7bde8` in `strata-upstream/main` for `strata-nemochonk` and shared core fixes). Never apply the `ncx` baseline blindly to every engine.
2. **Exclude non-target work** already missed by keyword filters: Blackwell-only (`sm_120`, NVFP4), AMD/HIP/Radeon, Apple Metal, Intel SYCL/Arc, AVX-512-only CPU paths, multi-GPU splits, Windows/WDDM-only paths, and quants we do not serve (`UD-Q4` on Qwen3.8).
3. **Check release notes & PR summaries** (`gh release list` / `git show <sha>`) to verify the card class, quant, and whether a headline gain came from a bug fix that does not fire here or a lossy routing shortcut.
4. **Separate runtime switches from source ports:** inspect the `New STRATA_* / NCX_* switches` section first. Anything already exposed as a switch goes to `strata-tuning` with zero rebuild.
5. **Cross-check rejected history** in `ADA_FIXES.md`, `docs/strata-tuning-matrix.md`, and `docs/engine-map.md` so rejected ideas (`STRATA_ROUTE_TAIL_SKIP`, `STRATA_ROUTE_PRIOR`, `STRATA_GR_NORM_FAST`, `STRATA_POLY_ASYNC_RETURN=1`, `STRATA_PCIE_COLD_PREFILL=1`, two-slot `bench-ncx-11742`, etc.) are not re-proposed without a new mechanism.

**Done when:** Every high-scoring commit and new switch is bucketed into one of four verdicts: `switch-trial` (`strata-tuning`), `port-candidate` (`adastrata-cherry-pick`), `boot-verify-overlap`, or `skip` (with one-line reason).

### Step 4: Outbound Upstream Triage (What to Post Upstream)

Classify local fork patches in `docs/ADA_FIXES.md` (plus any external-package patches in `l3ms/logs/results/`) into three outbound tiers before proposing any upstream PR or issue:

- **Tier 1 (ready to post):** `tools/check-patches.sh` reports `still-needed` upstream **and** the fix has hardware-measured evidence (boot log, GPU probe, or bit-exact test on RTX 4070 Linux).
- **Tier 2 (hold for GPU measurement):** offline-verified or modeled only — upstream `CONTRIBUTING.md` prohibits unmeasured performance claims, so measure on hardware first.
- **Tier 3 (do not post):** `possible-replacement` / `verify-overlap` / superseded upstream — verify upstream's own implementation before filing anything.

Always get explicit user approval before opening any public PR, issue, or comment on `Niko1221/Strata`, `simplexai-labs/PolyStrata`, or `V3sr/chonk.cpp`.

**Done when:** Every local patch is assigned an outbound tier (1, 2, or 3) with the target upstream repo and any missing evidence noted.

## Output Format

Report:
1. **Tracking snapshot:** `adastrata` HEAD, `upstream/main` baseline -> tip (+N commits, latest tag), `strata-upstream/main` baseline -> tip (+N commits, latest tag).
2. **Patch overlap table:** any patch flagged `possible-replacement`, `verify-overlap`, or `MISSING`.
3. **Ranked inbound shortlist (top 3–7 items):** commit/switch, target engine (`strata`, `strata-poly`, `strata-nemochonk`, or external package `qwen4`/`glimmer`), expected mechanism on RTX 4070 `sm_89`, and recommended next skill (`strata-tuning`, `adastrata-cherry-pick`, or `strata-engine-refresh`).
4. **Outbound upstream candidates (when requested or when Tier 1 changes):** Tier 1 ready-to-post items vs Tier 2 held for GPU numbers vs Tier 3 overlapped.
5. **Filtered / skipped summary:** brief count of excluded noise and any notable items explicitly rejected.
