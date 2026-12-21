> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/PLAN.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# NemoChonk performance plan — 2026-12-19 23:10 UTC

## Targets and constraints

- Decode: beat a fresh paired OMNI-V4 control. The historical 50.17 t/s row is a reference, not a substitute for that control.
- Prefill: later target is at least 750 t/s at exactly 4,096 templated tokens.
- Memory: keep at least 8 GiB host RAM available during daily-use candidates.
- Context: start at 2,048 tokens. Expand only after stability passes.
- Quality: fetched conversions must be bitwise identical. Promotion requires top-1/KLD evidence and a reference noise floor.
- The user approved GPU testing with `llama-swap` already paused. Keep it paused during this work.
- Run one GPU job at a time under `/tmp/inference-hillclimb.lock`.
- Use the performance CPU governor only for GPU measurements. Restore the prior power state afterward.
- Use control-candidate-control brackets, at least six decode samples, medians and spread, and exact token counts.
- No serving promotion, live config edit, commit, or push is authorized.

## Baseline and provenance

- Current reference binary: `vendor/strata-nemochonk-ab/src-pre/build-pre/strata-nemochonk`.
- Binary SHA-256: `035dbdf0aa47933b3da06ff63af0bbc070ce3ecdad4173ef097b84a75a6a82e4`.
- Source HEAD: `545158e5bb1efe057a134a6117883744731b8b47`.
- Source diff SHA-256: `5ffaa30a5116e465eda7cc3fd60d0715756a96c06800bd811a251e772de64284`.
- The exact binary behind the historical 50.17 t/s row is not fully proven. Record a fresh control binary hash and do not claim a direct delta until it exists.
- Historical prefill labels are unreliable. Actual lengths included 509, 2,191, and 4,325 tokens.

## Preflight at 23:10 UTC

- Router: `inactive`.
- GPU: 76 MiB used. Only `kwin_wayland` at 13 MiB was a compute client.
- Benchmark lock: free.
- MemAvailable: 43,183 MiB.
- Home disk: about 45 GiB free. `<DEV_ROOT>`: about 9.8 GiB free. `<MEDIA_ROOT>`: about 8.4 GiB free.
- CPU governor: `powersave`, so the bench gate failed. Change it only for the GPU window.
- Candidate patch: `.local/nemochonk-recovery/nemopin/strata-decode-prefetch.patch`.
- Patch check against current `src-pre`: rc=0. Four files, +764/-6.

## Experiment sequence

1. Rebuild the candidate in an isolated persistent worktree. Complete an independent static safety review.
2. Run native unit tests and default-off parity in the GPU window.
3. Measure the miss-fetch mechanism with `--cuda-graph 0`. Include pin-only and overlap arms. Do not mix in CUDA graphs or other new switches.
4. Accept a mechanism only if it beats both neighbouring controls and moves misses from `cpu_expert_misses` to `gpu_miss_fetches` without output or quality regressions.
5. Only after a measured win, test champion integration one switch at a time. CUDA graph compatibility is separate follow-up work because the current overlap is inert during graph capture.
6. Run exact-length prefill and the mandatory quality gate before any promotion.

## Ledger

Records go in `ledger.jsonl`. Failed and inconclusive runs stay in `PLAN.md` with the reason.

## Isolated harness ready — awaiting governor confirmation

- Harness: `harness/run_bracket.py`, with local copies of `probe.py`, `sweep/steady.py`, and `sweep/sweep_runner.py`. The live sweep files and configs are untouched.
- Dry run passed at `runs/20261219-182147/`; its `plan.json` records all eight arms and environments.
- Sequence: `ref_champ_a -> cand_off -> ref_champ_b -> mech_a1 -> mech_c1 -> mech_b1 -> mech_c2 -> mech_a2`.
- Champion arms use the reference/candidate binaries with the OMNI-V4 environment, `--cuda-graph 1`, and no wave-9 pin/overlap variables. Mechanism arms use the candidate, `--cuda-graph 0`, `NC_DEVICE_ROUTE=0`, six warmups plus six measured 384-token probes, and the A/C/B/C/A ladder. C uses `NC_PIN_EXPERTS_GB=2`; B adds overlap with `NC_DECODE_GPU_MISS_MAX=1`.
- Every arm gets a frozen per-arm `.eprof` copy, binary/profile/log hashes, exact completion-token checks, output hashes, PCIe/engine logs, `/proc/<pid>/io`, VRAM, and MemAvailable before load, after load, after first decode, and minimum during the arm.
- Abort rules: router active, another GPU compute client, binary hash drift, missing unit-test pass, governor not `performance`, RAM below 8 GiB, CUDA registration failure, missing pin/overlap receipt, zero eligible layers with overlap, fewer than six valid decode probes, wrong token counts, or output divergence.
- The candidate `nc_unit_test --help` invocation executed the test binary and printed `ALL UNIT TESTS: PASS`, but the output was not saved to a receipt. Rerun it under the GPU lock and save `receipts/unit-tests.log` before the bracket.
- The HTTP log does not expose `gpu_miss_fetches` or `cpu_expert_misses`; the runner marks counter evidence unverified. Do not promote on speed alone. Add counter instrumentation and independent review if the mechanism shows a win.
- User selected the root-governor route and replied `done`. Governor verified `performance` on all 16 policies, EPP `performance`, gate rc=0. Snapshot: `/etc/default/cpupower-service.conf.bak-20261219-183008`. Receipt: `receipts/cpu-power-state.txt`.
- Native tests rerun under `/tmp/inference-hillclimb.lock`: rc=0, `ALL UNIT TESTS: PASS`; receipt `receipts/unit-tests.log`.
- First bracket attempt `runs/20261219-183034/` was stopped after the first reference arm exposed a harness off-by-one: `max_tokens=384` yields 384 completion tokens and 383 rated decode tokens. No mechanism arm ran and no performance result is claimed. See its `ABORTED.json`.
- The isolated validator now requires exactly 384 completion tokens and 383 rated tokens, with `finish=length`, for every measured probe. Restart in a fresh directory.
- Corrected bracket started at `runs/20261219-183312/`, background process `process-376422128549-caa25c2ba62fb6e7566ad2e0`, console receipt `receipts/bracket-console-2.log`. Preflight recorded 45,971 MiB MemAvailable, router inactive, GPU 76 MiB, matching binary hashes, and frozen profile SHA-256 `514a096453add71954620346cc6b0ef647eca40a1dd8994727fa8baa4397b580`.
- That bracket aborted before mechanism arms when `ref_champ_b` produced an early-EOS probe (339 rated tokens, `finish=stop`). Completed rows are preserved in `ABORTED.json` and `partial-summary.json`; they are not a completed bracket.
- Reference-repeat evidence invalidated greedy byte parity: `ref_champ_a` vs `ref_champ_b` differed on five long outputs, including reasoning/content splitting. The harness now records combined content+reasoning hashes as diagnostics, requires exact final answers on correctness prompts, and uses teacher-forced top-1 for mathematical parity.
- The early-EOS integer prompt (1..120) was replaced with 1..500. Exact measured-probe counts remain 384 completion tokens and 383 rated tokens with `finish=length`.
- Teacher-forced default-off gate passed at `teacher-forced/default-20261219-184109/`: 1,023 positions per arm; reference-repeat floor 77 discordances; candidate 78 vs ref_a and 84 vs ref_b; documented noise allowance 97. Receipt: `receipts/teacher-forced-default-off.json`. This is top-1 parity within measured cross-boot drift, not candidate KLD.
- The speed bracket now refuses to start unless that teacher-forced receipt passes. Mechanism top-1 parity and fetch-counter evidence remain required before accepting or promoting a mechanism win.
- Revised speed bracket started at `runs/20261219-184337/`, background process `process-376422128549-baed4fa37e1a59ac6708a688`, console `receipts/bracket-console-3.log`. Preflight: 49,070 MiB MemAvailable, router inactive, GPU 76 MiB, governor `performance`, matching hashes, teacher-forced receipt pass.
- Completed valid arms in that run: ref_champ_a 50.700 t/s mean (six probes), cand_off 52.884, ref_champ_b 50.057, mech_a1 53.502. Minimum RAM stayed above 45 GiB. These are controls, not a mechanism win.
- `mech_c1` map mode failed before decode: kernel rejected `cudaHostRegister` at 0x7f2d92007000, 855,650,304 bytes (`Cannot map memory ... 0x33003 pages`). The patch printed pinned=0 and 0/28 eligible but continued; first HTTP request returned 500. This disproves the static fail-closed assumption. No overlap arm ran. Evidence is preserved in that arm directory.
- Read-only follow-up review spawned as child `nemo-pin-review`; requested report `review/pin-failure-followup.md`.
- Alloc-mode subset started with A/C/B/C/A only, `--arms mech_a1,mech_c1,mech_b1,mech_c2,mech_a2 --pin-mode alloc`, background process `process-376422128549-d1ddf86a89767e7ca120f603`, console `receipts/bracket-console-4-alloc.log`. C/B use `NC_PIN_MODE=alloc`, 2 GiB, and `NC_PIN_RAM_FLOOR_GB=8`. Dry run: `runs/20261219-185343/`.
- Alloc bracket completed exit 0 at `runs/20261219-185349/`; full analysis is in its `README.md`. Means: A1 50.774, C1 53.725, B1 49.004, C2 52.607, A2 53.216 t/s. All arms 7/7 correctness and six exact-length probes; minimum RAM stayed above 45 GiB.
- Paired verdict: C−A is +2.952 t/s then −0.609 t/s (pin-only neutral within drift). B−C is −4.722 and −3.603 t/s, with B slower on all six paired probes against both C controls. Overlap regresses at 2 GiB / one eligible layer / MISS_MAX=1. Do not sweep larger budgets yet.
- Counter receipts are still absent (`counter_receipt_present=false`); greedy text drift is diagnostic only. Mechanism teacher-forced gate launched at `teacher-forced/mechanism-alloc-20261219-190456/`, process `process-376422128549-c66402493d60eeff43ba0b94`.
- Independent follow-up review is complete at `review/pin-failure-followup.md`. It confirmed fail-open registration/alloc errors, missing error strings and last-error drain, zero-eligibility serving, and the likely stale-CUDA-error HTTP 500 mechanism. Exact CUDA error and 500 root cause remain unproven until new receipts exist.
- Fix brief prepared at `briefs/nemo-pin-fix.md`: fail-closed errors, zero-eligibility guards, HTTP 500 logging, opt-in `NC_HTTP_MISS_STATS=1` counters, device-attribute receipts, and a separate `build-decode-fix1`. Dispatch only after the current GPU gate ends to avoid CPU contention.
- Mechanism teacher-forced gate passed at `teacher-forced/mechanism-alloc-20261219-190456/`: 1,023 positions; C repeat floor 20 discordances; A−C1 24, C1−B 17, C2−B 20; allowance 32. Receipt `receipts/teacher-forced-mechanism.json`. No top-1 quality collapse was detected beyond measured drift; this is still not KLD.
- Fix implementation/build dispatched to child `nemo-pin-fix` after the GPU gate ended. Current governor remains `performance` for the subsequent verification window; router remains inactive.
- Fix1 build completed: engine `build-decode-fix1/strata-nemochonk` SHA `cc20d126eafa94ed556a52128a023cb75e3b3d0f8c638666e9883ca648263e77`; unit binary SHA `e7875a12171ac549361129013f243a121201dbc4dd856ae5f18b3629ca623c0e`. Build 14/14 targets, no new warnings; old `build-decode` preserved at `84981ec6…`. Increment patch `receipts/nemo-pin-fix1/nemo-pin-fix1-increment.patch` SHA `8bac620574146e59b66db97f1c7dbedd4f4cc10f6062516bc755b4b4a450b8ee`; full report `receipts/nemo-pin-fix1/result.md`.
- Fix1 adds fail-closed errors with error identity/drain, inert guards, HTTP 500 logging, opt-in counters, device-attribute probe, hardening, and four new tests. No GPU executable has run on this binary. Independent static review dispatched as child `nemo-pin-fix-review`; requested report `review/pin-fix1-static.md`.
- Independent fix1 review returned **GO** for supervisor native tests, failure injection, default-off parity, and mechanism arms; zero blocking defects. Report `review/pin-fix1-static.md`. R1–R3 gate promotion, R4 gates trusting counter evidence, R5 keep elastic out, R6 optional coverage. Harness now documents and enforces the strict R4 parser rule: health+chat endpoints only, HTTP errors abort, nonzero-lookup chat lines only.
- Harness switched to fix1 binary/hash and `receipts/unit-tests-fix1.log`; pre-fix teacher-forced receipts preserved as `*-pre-fix1.json`. Receipt validation now rejects a teacher-forced pass produced by a different candidate hash.
- Fix1 native test run **failed** at the new GPU parity test: map-mode `claim=FAIL` while `fetch_bytes=bytewise equal`; all three new CPU tests passed, alloc mode was not reached, overall `ALL UNIT TESTS: FAIL`. Receipt `receipts/unit-tests-fix1.log`. No failure injection, teacher-forced, or mechanism arm has run on fix1.
- Builder follow-up dispatched on `nemo-pin-fix` to diagnose claim readback with actual h_claim/error receipts, preserve the assertion, address review R3 span-end coverage, and build `build-decode-fix2` without GPU execution. Do not rerun the mechanism until the new native test passes and the increment is reviewed.
- Fix2 root cause: the fix1 **test** read uninitialized device memory for the untouched `-7` sentinel; the engine's event-ordered claim readback was already correct. Fix2 changes only `nc_unit_test.cpp`: device sentinel init, explicit sync/error/value receipts, real last-expert span-end coverage, pin-limit exclusion, and non-fail-fast mode coverage. Engine source and Build ID are unchanged from fix1.
- Fix2 binaries: engine `build-decode-fix2/strata-nemochonk` SHA `8f045fbe933cfe4659f6d90cfaf7d3b8154777573563af1056e47406d4c34c94`; unit `build-decode-fix2/nc_unit_test` SHA `45b6a91707803b29e64c940c5c5bd888d6802d4c8d4bc0bcfb4b5892c796ab22`. Increment patch SHA `12f514d6d51c4a963acd023151a6dcf2b50e90782daf564b39e1d3d24a54daca`; report `receipts/nemo-pin-fix2/result.md`. Build 14/14, no new warnings; no GPU test run yet.
- Fix2 test-only increment sent back to `nemo-pin-fix-review` for GO/NO-GO before rerunning native tests; requested report `review/pin-fix2-static.md`.
- Fix2 independent review returned **GO**, independently confirming the uninitialized-device-sentinel test bug and exact last-expert edge arithmetic. Report `review/pin-fix2-static.md`. R1/R2 remain promotion-only; R6 optional fallback/PROT_READ coverage remains open.
- Harness switched to fix2 engine SHA `8f045fbe…` and `receipts/unit-tests-fix2.log`. Full native suite passed rc=0: `ALL UNIT TESTS: PASS`. Claim receipts were `[-7,-7,0]` for pin-limit exclusion and `[4,-7,1]` for map and alloc, all init/sync/memcpy codes OK; both modes were bytewise equal at generous and exact span-end bounds. This confirms the fix1 root cause was the test’s uninitialized device sentinel.
- Failure injection passed at `receipts/failure-injection-fix2/summary.json`. Actual map `cudaHostRegister` failure: rc=1, `invalid argument (1)`, clean abort, no HTTP listener. Alloc RAM-floor clamp to zero: rc=1, zero-pinned inert guard, no listener; this does **not** claim an actual `cudaHostAlloc` failure was injected. Device probe: `cudaDevAttrPageableMemoryAccessUsesHostPageTables=0` and `cudaDevAttrHostRegisterReadOnlySupported=0`; map mode is not viable on this GPU, so use alloc mode.
- Counter harness now checks the runtime invariant `lookups = vram_hits + peer_hits + cpu_misses + gpu_fetches` and uses the strict R4 health+chat parser rule. Synthetic parser/invariant checks passed.
- Fix2 default-off teacher-forced gate started as background process `process-376422128549-65a468e2ef8eb73356e9b9f6`, console `receipts/teacher-forced-default-fix2-console.log`. Mechanism bracket remains blocked until this exact-hash receipt passes.
- Fix2 default-off gate passed at `teacher-forced/default-20261219-193636/`: reference floor 70/1023, candidate 83 vs ref_a and 82 vs ref_b, allowance 90; candidate receipt hash matches `8f045fbe…`. Receipt `receipts/teacher-forced-default-off.json`.
- Full fix2 bracket started at `runs/20261219-193932/`, process `process-376422128549-aa4caa0be4f9ed0f8745a7fa`, console `receipts/bracket-console-5-fix2.log`, with `--pin-mode alloc --miss-stats`. Preflight: 49,434 MiB RAM, router inactive, GPU 76 MiB, exact fix2 hash, unit and teacher-forced receipts pass. Champion arms have no counter env; mechanism arms have `NC_HTTP_MISS_STATS=1`.
- Full fix2 bracket completed exit 0; analysis saved in `runs/20261219-193932/README.md`. Means: ref 53.917/52.906, cand_off 51.973, A1 49.681, C1 52.168, B1 52.736, C2 50.487, A2 52.004 t/s. B executed 1,474 GPU fetches with zero invariant violations, but B−C medians are only +0.547/+0.936 t/s within control drift. Pre-fix measured a regression; fix2 measures a small positive delta. **Sign unresolved; no win claimed.**
- Focused 12-probe repeat started at `runs/20261219-195735/`, process `process-376422128549-ef1e4ca5f491601d39074146`, console `receipts/bracket-console-6-fix2-repeat12.log`, subset A/C/B/C/A with `TG_WARMUP=6 TG_PROBES=12`, alloc mode and counters. Preflight 49,502 MiB RAM. Driver now records warmup/probe/token counts in each validated receipt.
- Repeat completed exit 0; full analysis in `runs/20261219-195735/README.md`. Means: A1 52.689, C1 51.032, B1 49.407, C2 51.134, A2 52.964 t/s. B−C mean −1.625/−1.727, medians −2.914/−3.718, 10/12 pairs slower against both C controls; A/A and C/C mean drift only +0.276/+0.102. B executed 1,822 real fetches (0.0922% of lookups) with zero invariant violations, but overhead exceeds the tiny coverage benefit. Pin-only also shows no win.
- **Decision: stop the decode miss-fetch line at 2 GiB / one layer / MISS_MAX=1. Do not scale budgets.** Pre-fix and the 12-probe repeat show regression; the first fix2 six-probe positive result was not reproduced and was within drift. No decode promotion candidate. Next performance target: the separate chonk.cpp zero-copy PCIe prefill port.

## Prefill port review, corrected chonk mechanism, and next gate

- Recovered patch `.local/nemochonk-recovery/nemoport2/strata-chonk-prefill.patch` (SHA `d98d50db931a96a2d8c4153f11ec9cfc2669181d1b47502d928c5055ec1e7590`) is **NO-GO unchanged** per `review/prefill-ring-static.md`: its direct path registers PROT_READ mmap, proven to fail with EINVAL on this driver; its 6 GiB floor violates the current 8 GiB constraint; errors fail open; direct/bounce counters are absent; and its zero-registration fallback duplicates the existing GPU raw-conversion path. Do not build it unchanged.
- `review/prefill-ring-addendum.md` corrects the earlier chonk interpretation: the historical same-box `-lm none` arm used a persistent 46,512 MiB CUDA_Host model buffer allocated with `cudaMallocHost`, not PROT_READ `cudaHostRegister`. Chonk disables mmap registration by default on Linux. The earlier claims that chonk would necessarily run unpinned here are retracted.
- `receipts/uva-probe/summary.json` proves both `cudaMallocHost` and `cudaHostAlloc(Mapped|Portable)` provide UVA identity and correct direct kernel reads on this GPU. This is a 4 KiB correctness probe, not a bandwidth measurement.
- Fix2 alloc mode has succeeded repeatedly on the real model in decode arms at 2 GiB / one eligible layer, with exact outputs and real fetch counters. This corrects the first prefill review's stale RF5; it does not prove prefill-regime bandwidth or a win.
- Historical chonk pinned figures remain reference points only: about 775 t/s at an actual 2,191 tokens and 855 t/s at an actual 4,325 tokens, with `min_ram_mib=1553`. They are not exact-length, same-constraint controls. Historical decode was about 49.5 t/s.
- Revised R5: use a persistent `cudaMallocHost` arena, copy covered raw rows once at load, read arena addresses directly in the existing converter/cold-stage path with event joins, retain bounce for uncovered experts, assert UVA identity, fail closed, keep MemAvailable >= 8 GiB, record direct/fallback counters, and require byte-exact parity.
- Implementation caution: with `STRATA_PCIE_COLD_PREFILL=0` and decode PCIe fraction zero, current source leaves `enable_cold_stage` false. An explicit direct-prefill request must force cold-stage allocation and an appropriate `cold_min_t`, with rollback on failure, or the mechanism arm will be inert.
- Coverage caution: 2 GiB of layer-ordered whole-span copying may cover only about one of 28 layers. The design review must quantify whether pp512 can detect a win and whether a pin-only direct-off control or a bounded direct-converter probe is needed first. Do not import the decode neutrality result into prefill.
- Next dispatch: `nemoprefill` implements the minimal default-off branch in `<L3MS_ROOT>-wt/nemochonk-prefill-port` with CPU build only; `nemoprefill-design` independently reviews coverage, stream safety, allocator choice, and the minimal arm sequence. Briefs are in `briefs/nemo-prefill-direct.md` and `briefs/nemo-prefill-design-review.md`.
- No model arm is authorized until the actual diff passes independent static review and native tests. Then run exact-hash default-off teacher-forced parity and the smallest informative exact-pp512 paired bracket. Expand to pp2048/pp4096 only after a reproduced win with parity and counter evidence. No serving promotion regardless of result.

## Design review verdict: bounded probe before any full-model prefill arm

- Independent design review completed at `review/prefill-direct-design.md` (task `task-007`). The minimal direct-converter adaptation is architecturally sound if it handles host-source pointers, per-expert bounds, device context, forced-cold-stage rollback, and direct/fallback counters.
- The `STRATA_PCIE_COLD_PREFILL=0` inertness trap is confirmed from source: with decode PCIe fraction zero, cold-stage allocation stays disabled and the direct branch would never execute. Explicit direct-prefill must force the path and fixed `cold_min_t`, with fail-closed rollback.
- Keep fix2's `cudaHostAlloc(Mapped|Portable)` allocator. It is already engine-proven and UVA-equivalent to `cudaMallocHost` on this driver; switching allocators adds risk without functional gain.
- At 2 GiB, current layer-ordered whole-span copying covers exactly 1/28 layers: 1,711,276,032 B (~1.59 GiB), 512 of 14,336 experts, ~3.6% of expert bytes. An end-to-end pp512 delta would be well below drift. **NO-GO for a 2 GiB full-model bracket.**
- Immediate gate: a bounded standalone direct-converter bandwidth/parity probe using the exact fix2 kernel and real geometry, with interleaved direct/bounce pairs, 4 MiB/64 MiB/256 MiB/1 GiB bounded sizes, byte-exact OCP parity, and JSON receipts. Dispatched as `nemoprefill-probe`; brief `briefs/nemo-prefill-probe.md`.
- Any later full-model sequence must insert an arena-on/direct-off control between candidate default-off and direct-on to separate pinned residency from direct reads. Probe tie/regression means no full-model investment; a surprising win must repeat in a fresh process first.

## Wave 10 deliveries and independent static reviews

- `nemoprefill` delivered the default-off engine branch in `<L3MS_ROOT>-wt/nemochonk-prefill-port`; task `task-034` completed after a provenance-only Orcherd gate was resolved without a commit. CPU build passed 14/14 with no new warnings. Engine SHA `17c4925599c1e57c4d28213bfba8f75b70bf07a7e7422324ddcb4040ab93f44c`; unit SHA `45c74b7e9d4149f09ba8633050b5cf32a6a56356fec9ee8ddbe66fa4964c781c`; incremental patch SHA `a5762903fdea4872eafb44da528650b8d83309694e0fd30a66f7f32863fca26e`. No GPU executable has run.
- `nemoprefill-probe` delivered the standalone probe in `<L3MS_ROOT>-wt/nemochonk-prefill-probe`; initial task `task-028` completed. Clean CPU build passed; initial probe SHA `c7bbea2bcc054143ad7e41d4ee608ef8ab2bfcc84562ea583465ec7c16e485c7`; initial increment SHA `730f54683e3ab3fb1e162e8cd916cbb01ff850522be7d34577f584a325e8265e`. It uses the exact fix2 converter and real geometry, synthetic bytes clearly labeled, every-expert parity, and eight interleaved pairs. No GPU executable has run.
- Supervisor verified both increments apply cleanly to the preserved fix2 worktree; base HEAD remains `545158e5…` and base diff SHA remains `da1adda3…2552`.
- Independent probe review `review/prefill-probe-static.md` (task `task-035`) returned **NO-GO until two small fixes**: B1 early stop exits 0 with top-level `pass:true`; B2 the RAM pre-check reserves the arena but not the equal-size pageable source. Converter identity, geometry, bounce fidelity, parity/bounds, timing design for completed pairs, JSON hashes, and units otherwise passed. Fix pass dispatched as task `task-003`; the probe remains unrun.
- Independent engine review is in progress as `nemoprefill-review`, task `task-031`, requested report `review/prefill-direct-static.md`. It explicitly checks default-off inertness, direct bounds/events, forced-cold-stage rollback, the admitted raw-ring/LRU-promotion confound, decode-T interaction, counters, and test validity.
- Supervisor receipt rule for the eventual probe: reject early stop, skipped sizes, `pairs_completed != pairs_requested`, parity/CUDA/RAM errors, or hash drift even if a top-level pass field says true. Repeat any surprising win in a fresh process before designing a larger arena or model bracket.
- Probe fix pass completed as task `task-003`: early stop now exits 9 with `pass:false`, zero-pair sizes emit no measurement, per-size `measurement_complete` was added, and the RAM pre-check reserves arena plus pageable source with overflow-safe arithmetic. Clean CPU rebuild and six JSON parser cases passed; no GPU execution. New probe SHA `9e81aa0317f6404b4a8a17bfe6785539d7687bca109ffbba2410fd7fa1b4fb87`; new increment SHA `651dbaa0b7c565ede5265db2600b22d8767f444c6cd3c86c46be60e93bb138b0`. Targeted independent re-review is task `task-023`.
- Independent engine review `review/prefill-direct-static.md` (task `task-031`) returned **GO for native tests** and **NO-GO for any model arm**. Direct bounds/layouts/streams/teardown and forced-cold-stage rollback passed static review. Blocking B-1: the HTTP mid-request `reset_stats()` wipes prefill direct counters before the request-end receipt. Blocking B-2: the original control does not isolate direct reads because forced cold stage changes compute location and eager raw-ring ensure also changes fallback and LRU promotion. Required future control A2b′: same arena, `STRATA_PCIE_COLD_PREFILL=1`, `NC_GPU_RAW_CONVERT=1`, direct off, `NC_DECODE_PCIE_FRAC=0`; A3 adds only `NC_PREFILL_DIRECT_PIN=1`.
- Engine native tests ran under `/tmp/inference-hillclimb.lock` at 2026-12-20T02:01:59Z with router inactive, governor performance, MemAvailable 45,876 MiB, and exact reviewed unit SHA `45c74b7e…c781c`. Result rc=0, `ALL UNIT TESTS: PASS`; receipts `receipts/unit-tests-prefill-direct-preflight.txt` and `receipts/unit-tests-prefill-direct.log`. New direct parity passed for first and last expert with both `cudaMallocHost` and `cudaHostAlloc`: direct == bounce == load-time host conversion bytewise. This clears only the native-test gate; B-1/B-2 and the probe still block model arms. Post-test GPU returned to kwin-only and router remains inactive.

## Bounded probe result: reproduced large-work win, regime-dependent elsewhere

- Targeted re-review `review/prefill-probe-fix-static.md` (task `task-023`) returned **GO for one supervisor-run probe**. Both blockers were verified fixed; converter, timing, parity, and sweep code were unchanged. Post-fix binary SHA `9e81aa03…b4fb87`, source SHA `1bafa11b…35667`, increment SHA `651dbaa0…138b0`.
- Run 1 at 2026-12-20T02:05:49Z and fresh-process run 2 at 02:06:27Z both exited 0 with complete five-size sweeps, eight pairs per size, no early stop/skips/errors, exact expected hashes, UVA and RAM floors, and byte-exact parity for every expert. Independent validator `harness/validate_prefill_probe.py` recomputed every median/delta/throughput and passed 209 checks per run. Receipts are `receipts/nemo-prefill-probe/run{1,2}-{receipt.json,validation.json,console.log,preflight.txt,frontmatter.yaml}`.

| Arena / experts | Run 1 direct vs bounce | Run 1 speedup | Run 2 direct vs bounce | Run 2 speedup | Verdict |
|---|---:|---:|---:|---:|---|
| 4 MiB / 1 | 1.037 vs 1.296 ms | 1.25× | 0.518 vs 0.732 ms | 1.41× | direction repeats, magnitude unstable |
| 6.68 MB / 2, exact end | 2.070 vs 2.370 ms | 1.14× | 1.034 vs 1.256 ms | 1.21× | direction repeats, magnitude unstable |
| 64 MiB / 20 | 2.757 vs 5.605 ms, 24.24 GB/s | 2.03× | 10.339 vs 11.106 ms, 6.47 GB/s | 1.07× | **not reproduced; do not claim 2× here** |
| 256 MiB / 80 | 11.060 vs 22.276 ms, 24.18 GB/s | 2.01× | 11.052 vs 22.706 ms, 24.19 GB/s | 2.05× | **reproduced** |
| 1 GiB / 321 | 44.399 vs 97.502 ms, 24.16 GB/s | 2.20× | 44.454 vs 90.486 ms, 24.14 GB/s | 2.04× | **reproduced** |

- Every individual pair in both runs favored direct (all deltas negative), but the 64 MiB magnitude varied widely. Treat the mechanism as a reproduced **large-work** win only. Direct raw-read throughput includes conversion compute and must not be compared naively to the old 25 GB/s `cudaMemcpyAsync` probe.
- Scope limits: deterministic synthetic bytes, standalone per-expert destination guards rather than the engine's per-batch guards, no model load, no real-GGUF page-cache behavior, no end-to-end prefill or quality claim. The result justifies fixing the engine blockers and designing a matched-control model bracket; it does not justify serving promotion.
- Next: `nemoprefill` fixes the HTTP counter-reset blocker and adds arm-configuration receipts; `nemoprefill-design` uses both validated runs plus the engine review to recommend the smallest adequately powered arena/model bracket with the A2b′ matched control and explicit RAM arithmetic.

## Counter fix verified; bracket design moved to exact-token `--bench`

- Counter fix task `task-019` completed with new engine SHA `ac531967ab2eff2d960ca740dc820cff17d04e6a096825651973b141c96afcbe`, unit SHA `23a50ace8ea280ac228845fefc7504f228acdfc156a8fe49b7b7b2f96ab5e4cf`, fix increment SHA `f82e401a7c672a9fc34fc3696468df991c6555d7664d8817110ac8dadb95d397`, and full-vs-fix2 SHA `8a97b89167b422fcc5880deace147efef5d58c235cc5c8247a9225be00827fce`. CPU build passed; no GPU execution.
- Independent review `review/prefill-counter-fix-static.md` (task `task-001`) returned **GO for native tests on the new binary**. It verified two-way patch composition, exact counter preservation only at the prefill→decode boundary, the nonzero flow test, arm-configuration receipts, and accurate failed-launch counting. Model arms still require the new native pass, harness guards for FAILED receipts/output/conservation, and frac=0.
- Bracket design v1 (`review/prefill-model-bracket-design.md`) was rejected: it omitted the 28-layer lookup factor, lacked a post-candidate matched control, mixed CUDA-graph settings, and used incorrect control-receipt expectations. V2 (`review/prefill-model-bracket-design-v2.md`) corrected those structural issues but still relied on an unverified cold-miss multiplier for its 10–23% forecast and an unnecessarily complex HTTP exact-token construction. Neither design is approved for execution.
- Source inspection found a better existing measurement path: `nc_main.cpp` `do_bench` supports `--pp CSV --tg N --repeats N`, constructs exact token-ID prompts, resets state/stats per repeat, and times `forward_tokens` directly. It avoids HTTP prefix-cache reuse entirely. It resets stats after prefill, so task `task-002` adds an opt-in pp/rep marker and the existing miss/direct receipt lines after timing and before that reset. Brief: `briefs/nemo-prefill-bench-receipt.md`.
- Bracket design v3 task `task-005` will use this exact-token path with matched A2b′ controls before and after A3, all arms at `--cuda-graph 0`, private per-arm profiles, actual counter evidence, and no unsupported traffic forecast. Brief: `briefs/nemo-prefill-bracket-design-v3.md`. No model arm is authorized until the new patch and v3 design pass independent review and the new binary passes native/default-off gates.
