# Consolidating adastrata for the RTX 4070

## Decision

Maintain one [engine fork](https://github.com/carteakey/adastrata) for Linux CUDA sm_89. Build independent binaries so that each model can move or roll back separately. L3MS owns deployment, model paths, serving JSON and measurements. The fork owns source, build instructions and hardware compatibility. Keep shared hardware checks separate from per-model switches.

See the [adastrata maintenance plan](https://github.com/carteakey/adastrata/blob/develop/docs/ADA_MAINTENANCE.md) for the naming decision, upstream tracking, planned skill changes and order of work. This guide records the L3MS integration, acceptance checks and rollback procedure.

## Integration status

[develop at 1333c7de6](https://github.com/carteakey/adastrata/tree/1333c7de65bf6b1adbb1a8ac1f6523847844c900) contains the three build targets and the [five profile rules](https://github.com/carteakey/adastrata/tree/1333c7de6/profiles/rtx4070-12gb). Run `NCX_BUILD_TESTS=ON tools/build-ada.sh` in the fork. Use `tools/ada_profile.py` to check local JSON and prepare separate control and candidate files. The fork README describes the commands.

The [PolyStrata cold-link retry](https://github.com/carteakey/adastrata/commit/bff707d4d) followed as a separate commit. See [integration evidence](../logs/results/adastrata-integration-20261229/README.md), [Inkling qualification](../logs/results/inkling-adastrata-qualify-20261229/README.md), and [NemoChonk qualification](../logs/results/nemo-adastrata-qualify-20261229/README.md). On 2026-12-29 both `inkling-2-mini` (`vendor/adastrata-releases/<sha256>/strata-poly`, `bff707d4d`) and `nemochonk-95b-a7b-iq3s-vision` (`vendor/adastrata-releases/<sha256>/strata-nemochonk`, `e48a72cf4`, with `--conversation-cache-ckpts 3` and paired `vendor/strata-ncx-0244` Python control) entered live serving (leaving `vendor/polystrata-lean/build/strata-poly` and `vendor/strata-ncx-0244/build-ada/strata-nemochonk` untouched on disk for instant rollback). The default branch remains `polystrata-lean`, and `qwen38-flash-next-plat` stays on `vendor/polystrata-lean/build/strata` until a Qwen3.8 patch lands on `develop`. Archive tags preserve all previous branch tips.

## Deployment and repeatable comparisons

Build in a separate checkout. After qualification, run `python3 .agents/skills/adastrata-cherry-pick/scripts/pin_ada.py /path/to/strata-poly` from the serving L3MS root (or pass `strata-nemochonk`). Verify the printed SHA-256 directory against the tested executable. The helper copies bytes into `vendor/adastrata-releases/<sha256>/` without following future rebuilds. It never selects the release. Preserve the current JSON and its mirror, then change only the intended profile’s `exe`, retaining its Python control and working directory. Regenerate schemas, check local paths and checksums, and smoke-test before retiring any artifact. Restore the previous JSON for rollback. On a fresh host, restore the matching binary first. A different digest needs a new qualification.

Source comparisons reject identical bytes before taking the GPU, including symlinks and copies. Switch experiments require one binary and a real environment change. Use the archived control JSON with `CONTROL_JSON` for historical comparisons. See [Inkling’s corrected cold-link counts](inkling-2-mini-optimization.md) and [NemoChonk’s independent reference](../logs/results/nemo-independent-20261229/README.md).

## Upstream review on 2026-12-29

The audit reached PolyStrata `929e0abdd` and Strata `60ae5d102` (v0.2.46). All eight fork checks passed. Keep the local PCIe retries pending equivalent cold-start evidence.

- PolyStrata `0b07279e2` combines a BF16 draft head, an all-cached bypass and Qwen4 prefill changes. Inkling uses a Q8_0 DFlash 2 draft with partial expert residency. No direct match has been established for this profile.
- Strata `431060661` bundles changes across engines. The ncx main-file changes adjust CPU sampling and HIP defaults. The [isolated vision allocation trial](../logs/results/ncx-vision-retry-20261229/README.md) still ran out of memory in resident mode. Keep borrowed vision.
- Strata `48e66ea35` was already [tested and rejected](../logs/results/ncx-kv-stream-20261229/README.md) for the current NemoChonk profile.

## Branches and sources

| Source | Integration decision |
|---|---|
| `polystrata-lean` at `d0dfb7d29` | Start `develop` here. Preserve the existing Strata and PolyStrata targets and the Metal/SYCL pruning. Keep this default branch stable during qualification. |
| `ncx-0244` at `3f4f6c064` | Import the CUDA dependencies of the daily NemoChonk vision engine as an isolated third target. Keep the matching Python control package. |
| `ncx-0244-11861` at `5a3b8b8c8` | Port image cancellation and opt-in batching separately. Compare with the original build and test STOP, recovery and image history. |
| `ncx` at `31c271293` | Preserve the 0.2.42 line and the text fallback at `533453778`. Both revisions have archive tags. |
| `bench-ncx-11742` at `3632e8432` | Keep experimental. Two slots lost prefix reuse in [agent tests](../logs/results/agent-20261226/README.md). |
| Qwen4 and Glimmer | Retain the installed external engine and control pairs. Revisit source integration only with compatible model, tokenizer, drafter and server support. |

For each refresh record exact upstream Strata and PolyStrata revisions. Use upstream tracking refs for comparison, short-lived experiment branches for isolated changes and selective ports into develop. Create a stable main branch only after acceptance. Keep tagged revisions, binaries and configs available. Avoid rewriting upstream history or replacing the default branch during integration.

## Branch cleanup

On 2026-12-29 the fork went from 12 branches to two. [develop](https://github.com/carteakey/adastrata/tree/develop) holds integration work. [polystrata-lean](https://github.com/carteakey/adastrata/tree/polystrata-lean) remains the default and the lean serving baseline. The other ten tips and the exact text fallback are [archived](../logs/results/adastrata-integration-20261229/archive-tags.tsv). Each tag starts with `archive/2026-12-29/`.

| Tag suffix | Preserved commit | Purpose |
|---|---|---|
| `ncx-0244` | [`3f4f6c064`](https://github.com/carteakey/adastrata/commit/3f4f6c0646f56ebc2471355a9664f97252bed416) | Daily vision rollback |
| `ncx-0242-topk` | [`533453778`](https://github.com/carteakey/adastrata/commit/53345377813255cb77a4e8ab5d06c9fe0c1c7c8a) | Exact served text fallback |
| `ncx` | [`31c271293`](https://github.com/carteakey/adastrata/commit/31c271293805d6444df2b3abc5bba387418a4750) | Earlier vision line |
| `ncx-0244-11861` | [`5a3b8b8c8`](https://github.com/carteakey/adastrata/commit/5a3b8b8c850b10e4cdcb0ed6721fdb2a77a640c0) | Image cancellation and batching |
| `bench-ncx-11742` | [`3632e8432`](https://github.com/carteakey/adastrata/commit/3632e84326cf210a793255b0faba40a29b09145c) | Two-slot trial |
| `nemochonk-engine` | [`688ffeeb1`](https://github.com/carteakey/adastrata/commit/688ffeeb1e59f4b9384ce4da4990ab38bde4f75e) | First engine import |
| `local/nc-iq3s-fast-cpu` | [`a517c25b4`](https://github.com/carteakey/adastrata/commit/a517c25b4fcb93861cf11e695a421ef2ae2d5831) | CPU and GPU IQ paths |
| `local/nc-mxfp4-cand` | [`69a23afa3`](https://github.com/carteakey/adastrata/commit/69a23afa3668873bccde5df7a422dff3b19017b3) | MXFP4 split and kernels |
| `local/poly16-force-block-draft` | [`21acc31d9`](https://github.com/carteakey/adastrata/commit/21acc31d9d58d017f1d5c3cacde65e364ba60386) | Block drafting trial |
| `local/v0.1.30-thp` | [`69171c0db`](https://github.com/carteakey/adastrata/commit/69171c0db63bcdd666621a2a76750e8c7f2461d4) | Huge pages |
| `local/v0.2.32-external-ple` | [`c902512a6`](https://github.com/carteakey/adastrata/commit/c902512a64865c5f7cc170586dbb546f33618ec0) | External PLE and link wakeup |

The backup restored all 12 original tips and 15,911 commits in an empty repository with a clean full Git integrity check. The remote archive hashes matched before and after atomic deletion. A fresh fetch of both branches and the 11 tags contained all 15,911 prior commits plus the README update at `51453507a`. No prior commit was missing. Local worktrees were preserved. Use a separate checkout to recover an old release, for example

```bash
git fetch origin tag archive/2026-12-29/ncx-0244
git worktree add -b restore/ncx-0244 ../ncx-0244-restore refs/tags/archive/2026-12-29/ncx-0244
```

## Execution and acceptance

1. Inventory tracked and untracked changes, branch tips, toolchain and installed profile mappings. Preserve local work in other trees.
2. Build all three targets from a clean checkout. Isolate incompatible headers, retain notices, verify CUDA architecture and compare executable versions and CLI schemas with the serving copies.
3. Establish a hardware profile for 12 GB Ada and separate per-model compatibility rules. Review PCIe warm-up and VRAM budgeting across engines. Preserve Qwen3.8 mmap PLE, Inkling block drafting and synchronous return, and Qwen4's existing fast-link exclusions. Test [NemoChonk memory settings](../logs/results/nemo-4070-20261229/README.md) independently from source changes.
4. Benchmark unchanged settings first. Use the [runbook](bench-runbook.md), private router and GPU slot. Require performance governor, 12 GiB available RAM or the higher model requirement, host link at least 20 GB/s, isolated expert profiles, six warmups and four probes. Compare live, candidate and live again. Record startup, first token, decode, cache reuse, peak memory, long context, images, tools, cancellation and recovery where applicable.
5. Before each promotion, verify teacher-forced top-1 and KLD on identical IDs with a repeated reference and individual ablations. Use same-GGUF llama.cpp F16 KV or the full-vocabulary serving reference. Require accuracy within one binomial standard error and KLD well below 0.013. Reject unexplained regressions. Keep raw evidence in L3MS.
6. Promote independently only after qualification. Snapshot the router config, change one target and its benchmark mirror, regenerate schemas, validate local paths and smoke test. Restore the previous binary, control and config together on failure. Retain packaged Qwen4 and Glimmer until qualified replacements exist.

See the [engine map](engine-map.md) for ownership. GitHub Issues in carteakey/l3ms tracks committed work.
