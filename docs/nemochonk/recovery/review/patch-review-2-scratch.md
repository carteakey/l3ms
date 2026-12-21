> Sanitized archive of `.local/nemochonk-recovery/review/patch-review-2-scratch.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Independent re-review 2: revised NemoChonk compact/scratch and skew patches

## Outcome

**Promote to build: NO, not yet.** S1 is fixed statically, but S2 still permits unvalidated compute geometry and Fix 4 still skips an explicit MTP cap instead of cleanly rejecting or composing the settings. Independent application of the two split patches is verified; clean sequential composition is not. The supplied combined v2 patch reverse-checks cleanly, but inherits the same S2 and Fix 4 blockers. Do not promote any variant to serving.

Scope was CPU-only and read-only except for this report. No source, patch, fixture, or shared checkout was edited. No GPU, model launch, benchmark, nvcc/full build, service change, commit, or push was run.

- Baseline: `vendor/strata-nemochonk-ab/src-pre`, detached HEAD `545158e5bb1efe057a134a6117883744731b8b47`.
- Dirty diff before and after all checks: `5ffaa30a5116e465eda7cc3fd60d0715756a96c06800bd811a251e772de64284`.
- Diff stat: 10 files changed, 2,357 insertions, 198 deletions. Status showed only those 10 modified files and no untracked files.
- Patch SHA-256 values matched the author report:
  - compact `49d48b394a35a1ce6cb3a10661e796bca93518e46518c1db089d378700066bb4`
  - skew `a09709f8643181128bc5b4ad512d2ac8560d5a03078c8bb4cbaee9c432c8f3f6`
  - combined v2 `bb1552631f6f081c51e4236e9f371f029b88023e6bd2213459d32946fd7cac54`

Citation shorthand below:

- `compact:` = `.local/nemochonk-recovery/nemoscratch/split/compact/engine/src/nemochonk/nc_engine.cu`
- `skew:` = `.local/nemochonk-recovery/nemoscratch/split/skew/engine/src/nemochonk/nc_engine.cu`
- `combined:` = `.local/nemochonk-recovery/nemoscratch/worktree/engine/src/nemochonk/nc_engine.cu`
- `baseline:` = `vendor/strata-nemochonk-ab/src-pre/engine/src/nemochonk/nc_engine.cu`

## Verdict summary

| Item | Verdict | Basis |
|---|---|---|
| S1 budget feasibility | **Fixed statically** | Conservative minimum clamp, initial and final byte checks, zero-cost greedy skip, MTP share, and fallback all precede installation/allocation. Hardware byte accounting remains unverified. |
| S2 compact geometry | **Still blocking** | Non-multiple caps still apply; the warning uses Tmax rather than actual forward length; allocation remains coupled to compute `opts_.max_chunk`. |
| Fix 3 zero gain/ties | **Fixed in code** | Zero-gain stop and fewest-slots/then-index tie-break are present. The top helper comment still describes only lowest-index ties. |
| Fix 4 MTP-cap combination | **Still blocking** | Skew runs first, then the code warns, resets skew if needed, sets `mtp_slot_cap=-1`, and continues. This is neither clean rejection nor honoring the explicit cap. |
| Fix 5 scope/reporting | **Fixed statically for the original scope and log-reporting request** | Single-GPU/no-peer/all-GGUF gate, eligible-set wording, and min/mean/max receipt are present. The later GPU summary still collapses the value to an explicitly labelled minimum. |
| Fix 6 comments/arithmetic | **Partial** | Terminology improved and old +24 claims removed, but the new 16.8 slots/layer figure is arithmetically inconsistent and the tie comment is stale. |
| Default-off inertness | **Fixed statically; binary A/B pending** | All new allocator/cap/reporting paths are guarded and the original MTP-cap and reporting branches remain when skew is off. |
| Split-patch separability | **Partial / composition unverified** | Each patch applies independently, but shared helper hunks start at the same origin and the supplied check receipts do not prove sequential composition. |

## Apply and transformed-source verification

Run from `vendor/strata-nemochonk-ab/src-pre` with `P=<L3MS_ROOT>/.local/nemochonk-recovery/nemoscratch`:

```bash
git apply --check "$P/strata-compact-scratch.patch"
git apply --check "$P/strata-skew-slots.patch"
git apply --check "$P/strata-compact-scratch.patch" "$P/strata-skew-slots.patch"
git apply --check "$P/strata-skew-slots.patch" "$P/strata-compact-scratch.patch"
git apply --check "$P/strata-scratch-skew-v2.patch"
git apply --check "$P/strata-compact-scratch.patch" "$P/strata-compact-scratch.patch"  # control
```

Results, in the same order: **rc=0, 0, 0, 0, 0, 0**. The duplicate-compact control also returning 0 is important: multi-patch `git apply --check` is not proof that the second patch was checked against the first patch's transformed output.

Reverse checks against the author's supplied transformed sources all returned **rc=0**:

```bash
cd "$P/split/compact" && git apply --check --reverse "$P/strata-compact-scratch.patch"
cd "$P/split/skew"    && git apply --check --reverse "$P/strata-skew-slots.patch"
cd "$P/worktree"      && git apply --check --reverse "$P/strata-scratch-skew-v2.patch"
```

Transformed `nc_engine.cu` SHA-256 values were respectively `6a8facd9e38027f51cc3cdff2021b47e23b2aff0979641fa26ad351397b03b3d`, `e13aafd3b72ae2a9451847da8cc3d5cce6cb0fc2e99b3c8bc1e1a117a024297c`, and `eed8efd0b64e2e59b2dd952bd578afc5521318c7fc3408ecd580115c32ff645`.

Verbose GNU `patch --dry-run` was also run for compact-then-skew, skew-then-compact, and duplicate compact using:

```bash
cat "$P/strata-compact-scratch.patch" "$P/strata-skew-slots.patch" | \
  patch --dry-run --verbose --batch --no-backup-if-mismatch -r /dev/null \
  engine/src/nemochonk/nc_engine.cu
```

Both orders returned **rc=0**, but duplicate compact also returned **rc=0** and every hunk was reported at its original line. Thus this dry-run mode also does not establish sequential composition. No actual sequential transformed source was supplied or generated under the one-report write constraint.

## Static C++ findings

### S1: final skew usage cannot exceed the byte budget before installation

**Verdict: fixed statically.**

- Uniform byte budget is computed at `skew:4885-4888`.
- Non-skewable/MTP share and maximum skewable slot cost are collected at `skew:4890-4896`; the minimum clamp uses `(budget_b-mtp_share_b)/(skewable*max_eb_skewable)` at `skew:4897-4907`.
- Initial usage includes every layer, including the MTP share, at `skew:4909-4914`. Any residual over-budget initial state clears `slots` and retains uniform allocation at `skew:4916-4922`.
- Zero-cost layers are excluded from greedy selection at `skew:4929-4933`; the zero-gain stop is at `skew:4941`.
- Final usage is checked at `skew:4946-4952`. Only a nonempty, within-budget vector is installed into `moe_slots` at `skew:4955-4975`.
- Elastic reservation happens later at `skew:5028-5046`, and physical loader calls later still at `skew:5066-5075`.

This closes the original over-budget installation path by inspection. Actual CUDA/loader byte accounting and elastic behavior still require hardware A/B.

### S2: compact scratch remains a compute-geometry change with incomplete guards

**Verdict: still blocking.** Documentation is substantially better, but the original functional restriction is not met.

- Caps below 32 silently fall back to 512 rather than being rejected with an error: compact patch lines 37-42; actual `compact:3911-3919`.
- A non-multiple cap only warns and is still assigned to `Tmax`: compact patch lines 60-72; actual `compact:4243-4255`.
- The warning tests `Tmax % cap`, not the actual forward length. The real loop uses `chunk=min(T-done, opts_.max_chunk)` at `baseline:5344-5347`. Example: Tmax=4096 and cap=512 produce no load-time remainder warning, but an actual T=513 forward becomes chunks 512 and 1.
- That one-token remainder can select the register recurrence rather than WY (`baseline:53-65,2722-2736`) and enters `dec_q8=(chunk<=6 && is_gguf)` at `baseline:5413-5414`. MTP depth also remains coupled to `opts_.max_chunk` at `baseline:5627-5629`.
- Allocation and compute remain coupled through `opts_.max_chunk=Tmax` at `compact:4257`, followed by Tmax-sized allocations at `compact:4264-4265` and the forward loop above.

**Required before build promotion:** either separate scratch allocation capacity from compute `max_chunk`, or hard-restrict/reject unsupported caps and actual forward remainder geometries. Add actual C++ tests for non-multiple caps and for Tmax=4096/cap=512 with actual T=513, including WY/register, `chunk<=6`, and MTP paths. A warning plus an experimental label does not satisfy the original restriction requirement.

### Fix 3: zero-gain and tied-gain allocation

**Verdict: fixed in code; comment cleanup remains.**

- Zero gain stops the loop at `skew:4941` (skew patch line 148).
- Equal gain/cost ratios prefer fewer current slots and then the lowest index at `skew:4934-4939` (skew patch lines 141-146).
- The top helper comment at skew patch line 12 still says only "Ties are broken by lowest layer index," while the implementation comment at patch lines 130-131 correctly describes both levels.

### Fix 4: `NC_SKEW_SLOTS` plus `NC_MTP_VRAM_SLOTS`

**Verdict: still blocking.**

- Skew is allowed to run and install first at `skew:4844-4975`.
- Only afterward does the combination check run at `skew:4981-4997`. It prints a mutual-exclusion warning, resets `moe_slots` if skew was applied, sets `skew_applied=false`, and then sets `mtp_slot_cap=-1` at `skew:4991-4995`.
- Execution continues into elastic/physical allocation; there is no load error or clean rejection. The explicit MTP cap is skipped even when skew was not applied.
- The combined source makes the behavior explicit at `combined:5056-5065`, especially line 5065: `mtp_slot_cap = -1; // also skip the MTP cap; user must choose one switch`.

**Required before build promotion:** reject the combination before running either allocator, or implement a composed budget that honors the explicit cap. Do not claim rejection while both settings are overridden and loading continues.

### Fix 5: eligible scope and nonuniform reporting

**Verdict: fixed statically for scope and log reporting, with a summary limitation.**

- Scope requires one GPU, no active peer, and non-null `gguf_src` for every entry at `skew:4848-4852`. This matches the baseline loader's actual GGUF/non-GGUF selection pointer at `baseline:4874-4879`.
- Unsupported scope and missing/unusable profiles retain uniform slots with warnings at `skew:4854-4862`.
- The allocator receipt reports **min/mean/max**, says `nonuniform`, and labels covered hits as the `GGUF eligible set` at `skew:4967-4973`. The author report understates this by mentioning only the later minimum.
- The later `report_slots` path stores only the minimum across trunk layers and emits an explicit nonuniform warning at `skew:5048-5065`; the original first-trunk-layer logic is preserved when skew is off at `skew:5060-5064`.
- The final GPU line still prints that single value as `slots/MoE` at `skew:5191-5197`. The separate warning labels it as a minimum, but this later summary line itself does not carry min/mean/max.

### Fix 6: comments and arithmetic

**Verdict: partial.**

- "Greedy marginal hits-per-byte" and "NOT proportional allocation" are now stated at skew patch lines 7-13, and the old unsupported +24 claims are removed.
- The new compact comment says approximately 1.5 GiB is worth **16.8 slots/layer** at compact patch lines 21-24 and actual `compact:3899-3902`. That number is not derived from the stated inputs.
- Baseline slot size is 3,342,336 bytes from `baseline:4006-4009`. The previously established linear-buffer sizes give an exact reduction of `1,847,328,768-230,916,096=1,616,412,672` bytes, or **1.505401611 GiB**. Across 28 layers this is **17.2720588 slots/layer**. Even using rounded 1.5 GiB gives **17.2100840**. The stated 16.8 implies only **1.4642578125 GiB**.

Independent arithmetic command:

```bash
python3 -B -c 'slot=3342336; full=1847328768; compact=230916096; exact=full-compact; print(exact, exact/2**30, exact/28/slot, 1.5*2**30/28/slot, 16.8*28*slot/2**30)'
```

Output: `1616412672 1.505401611328125 17.272058823529413 17.210084033613445 1.4642578125`.

### Default-off inertness

**Verdict: fixed statically; not a binary result.**

- Compact is environment-guarded at `compact:3903-3909` and its cap block is skipped when off at `compact:4243`.
- Skew allocation is guarded at `skew:4844-4845`; the MTP combination override requires `nc_skew_slots_on()` at `skew:4987`, so the original MTP-cap branch at `skew:4997` remains reachable when skew is off.
- Non-skew reporting uses the original first-trunk-layer branch at `skew:5060-5064`.

Binary/load A/B is still required for receipts, VRAM, tokens/logits, and performance.

### Split-patch separability

**Verdict: independent application verified; clean sequential composition unverified.**

- Both patches insert helpers with a hunk headed `@@ -3882...` at patch line 3. Their helper context therefore overlaps rather than occupying disjoint regions.
- Each split transformed source reverse-checks independently, and combined v2 reverse-checks as a single patch.
- The duplicate-control results above invalidate the supplied multi-patch checks as proof of sequential composition. This is not proof that GNU patch cannot compose them with offsets/fuzz; it means the clean-composition claim has not been demonstrated by inspectable transformed output.

For independent A/B, continue to treat the split patches as separate baseline variants. For a combined build, use the supplied v2 as the reviewable artifact or provide actual compact-then-skew and skew-then-compact transformed sources/rebased helper hunks. Do not claim clean two-patch composition from the current receipts.

## Offline fixtures

Command run from `<L3MS_ROOT>`:

```bash
python3 -B .local/nemochonk-recovery/nemoscratch/fixtures/skew_compact_fixtures.py
```

Result: **rc=0, 28 passed, 0 failed**. These are Python models, not proof of the C++ behavior:

- Fix 4 returns early at fixture lines 61-63, before modeling allocation. Actual C++ runs skew first and then undoes it/skips the cap at `skew:4844-4997`.
- The compact model at fixture lines 153-167 checks only `tmax % cap`; it does not model actual forward T, remainder chunks, WY/register selection, `chunk<=6`, or MTP behavior.
- The zero-byte assertion at fixture line 207 is `applied is not None`, which is weak for a boolean result; the useful slot check is conditional at lines 209-210.

The author log's nvcc syntax-check claims were not independently rerun and are not relied on here.

## Build/GPU A/B still required after static fixes

- Full sm_89 build of each independent variant and combined v2; no build result is claimed by this review.
- Default-off binary A/B for load receipts, VRAM, output tokens/logits, and performance.
- Compact: measured VRAM/slots and prefill throughput; actual-length remainder cases; non-multiple and below-32 inputs; WY/register and `chunk<=6` selection; MTP depth/cache behavior; teacher-forced top-1/KLD.
- Skew: final bytes per GPU, actual placed experts and hit rate, zero/tied/skewed profiles, infeasible minimums, zero-byte layers, MTP-cap combinations, elastic allocation, and every scope fallback.
- Mandatory quality gate before any serving promotion.

## Recommendation

**No promote-to-build yet.** Fix S2's actual-forward remainder/restriction problem and Fix 4's cap-skipping behavior first. Correct the 16.8 arithmetic and stale tie comment. Use combined v2 as the single combined artifact or supply inspectable sequential transformed sources before claiming split-patch composition. After those static corrections, run the full build and GPU A/B matrix above; serving remains prohibited until the quality gate passes.
