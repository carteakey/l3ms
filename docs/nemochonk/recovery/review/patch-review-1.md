> Sanitized archive of `.local/nemochonk-recovery/review/patch-review-1.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Independent review: recovered NemoChonk KLD and scratch/skew patches

Scope: CPU-only, read-only review of the current dirty `vendor/strata-nemochonk-ab/src-pre` at HEAD `545158e5bb1efe057a134a6117883744731b8b47`, dirty-diff SHA-256 `5ffaa30a5116e465eda7cc3fd60d0715756a96c06800bd811a251e772de64284`. No source or patch was edited. No GPU, model, benchmark, build, service, commit, or push was run.

Patches reviewed:

- KLD: `.local/nemochonk-recovery/nemocuda2/nemocuda-logits.patch`, SHA-256 `c93b95f4480c60d713fdb0998c8e3e231398a7a2b2bdd0a45f08f8bcd6c910ef`.
- Scratch/skew: `.local/nemochonk-recovery/nemoscratch/strata-scratch-skew.patch`, SHA-256 `d23f3be456d51042b68a4f6a7d1b6f49efe09d74accc7f3f81407966d889457c`.

## Verdicts

| Patch | Verdict | Reason |
|---|---|---|
| KLD logits | **changes required; not ready for gate use** | The default binary layout, vocab sizing, successful-row count, default `--follow` mapping, and default-off path are sound by inspection. Final I/O integrity is not checked, non-default `score_first` is not representable in the format, and the compare/gate integration can accept incomplete chunk sets and lacks the claimed row `metric`. |
| Scratch/skew | **block; not ready for experimental promotion** | The skew allocator can exceed its own byte budget and still install the result. The compact switch changes compute geometry, not just allocation. Slot-gain comments are not supported by their own arithmetic. Default-off inertness looks correct statically, but build and GPU A/B evidence is still required. |

## Apply verification

All commands were run from `<L3MS_ROOT>/vendor/strata-nemochonk-ab/src-pre` with absolute patch paths:

```bash
git apply --check <L3MS_ROOT>/.local/nemochonk-recovery/nemocuda2/nemocuda-logits.patch
git apply --check <L3MS_ROOT>/.local/nemochonk-recovery/nemoscratch/strata-scratch-skew.patch
git apply --check <L3MS_ROOT>/.local/nemochonk-recovery/nemocuda2/nemocuda-logits.patch <L3MS_ROOT>/.local/nemochonk-recovery/nemoscratch/strata-scratch-skew.patch
git apply --check <L3MS_ROOT>/.local/nemochonk-recovery/nemoscratch/strata-scratch-skew.patch <L3MS_ROOT>/.local/nemochonk-recovery/nemocuda2/nemocuda-logits.patch
```

Results, in the same order: **rc=0, rc=0, rc=0, rc=0**. Thus each patch applies independently and together in either order. `git diff | sha256sum` before and after the checks remained `5ffaa30a5116e465eda7cc3fd60d0715756a96c06800bd811a251e772de64284`; the checks did not alter the dirty tree.

# 1. KLD logits patch

## What checks out

- **Header layout:** patch lines 49-50 write two native `int32` values, vocab then rows, followed by float32 rows. `bench-models/qwen4-strata-kld.py:47-52` reads exactly that layout at offset 8 with shape `[rows, vocab]`. This is little-endian on the current host; the format has no explicit portability marker.
- **Vocab sizing:** the header uses `eng.config().vocab_size` (patch line 49). The engine resizes `out_last_logits` to `cfg_.vocab_size` before the D2H copy (`nc_engine.cu:5585-5588`), and `score_emit` writes `slogits.size()` floats (patch lines 60-63). `read_dump()` rejects a header vocab different from the reference (`qwen4-strata-kld.py:50-51`). These sizes match by construction; an explicit runtime equality check is still needed for corruption resistance.
- **Declared versus actual rows on success:** existing validation constrains `first` to `1..n_sid-2` (`nc_main.cpp:780-785`). The initial emit plus the loop at `nc_main.cpp:829-843` emits exactly `1 + (n_sid - 2 - (first + 1) + 1) = n_sid - 1 - first` rows, matching patch line 42. This holds only on a completely successful run; there is no final independent file/row validation.
- **Default `--follow` mapping:** the engine default is `first=n_sid/2` (`nc_main.cpp:780`), and the reference uses `first=n_ctx//2`, `n_scored=n_ctx-1-first` (`qwen4-strata-kld.py:28-29`). For the gate's 1,024-token chunks, both are 512 and 511 rows. Patch rows cover input positions `first..n_sid-2`; `compare --follow` maps row k to `p=first+k`, then uses reference row `j=p-first` and next token `tokens[ci][p+1]` (`qwen4-strata-kld.py:244-261`). Row k therefore predicts token `first+k+1`; there is no off-by-one in the default gate shape.
- **Default-off inertness by inspection:** the file is opened only when `--score-logits` is nonempty (patch lines 41-55), and row writes occur only when `lfs.is_open()` (lines 62-69). The existing argmax still reads the same unmodified `slogits`. No engine state is changed. This is a static conclusion, not a binary A/B result.

## Blocking correctness and integration issues

### K1. Final write integrity is not established

Patch lines 62-68 check each row write and return false; the existing caller returns nonzero (`nc_main.cpp:839-842`). Open and header writes are also checked (patch lines 43-54). However:

- Final `lfs.flush()` is unchecked and there is no checked `close()` (patch lines 77-80). A delayed disk-full or NFS error can therefore still return success.
- There is no final `rows == n_score_rows` assertion, no per-row `v == header_vocab` assertion, and no actual-file-size check.
- `read_dump()` trusts the declared header shape (`qwen4-strata-kld.py:47-52`) rather than checking `file_size == 8 + rows*vocab*4`. Short files may fail later in `memmap`, but that is not a writer-side guarantee; extra data is not explicitly rejected.
- Failed runs leave partial files with a full declared row count.

**Required fix:** check final flush and close, assert actual rows/vocab/byte count, and write to a temporary file followed by an atomic rename only after successful close. Remove or quarantine partial output on every failure. Add a disk-full/write-failure test before using the file for a quality decision.

### K2. The compare integration accepts incomplete chunk sets

`qwen4-strata-kld.py:189-190` rejects only `len(dumps) > n_chunk`; fewer dumps are accepted. The recovery report's proposed `strata-c*.logits` glob can therefore omit a chunk and still produce a row over the remaining positions while carrying the whole-base token digest. `read_dump()` also trusts each file's declared row count instead of requiring the expected 511 rows.

**Required fix:** for gate comparison require exactly `n_chunk` files, exactly `n_scored` rows per file, matching token/chunk identity, and exact byte length. Add missing-file, short-file, extra-row, and wrong-vocab fixtures.

### K3. Non-default `--score-first` cannot be graded correctly

The engine accepts any `first` in `1..n_sid-2` (`nc_main.cpp:780-785`), but the binary header stores only vocab and row count (patch lines 41-50). `compare --follow` always uses the reference's `n_ctx//2` (`qwen4-strata-kld.py:244-245`). A non-default engine `score_first` therefore maps rows to the wrong reference positions or skips them.

**Required fix:** either restrict `--score-logits` to the reference default `n_sid/2`, or store and pass the engine's first position and require it to match the reference. Add a non-default-`score_first` refusal test. The current default gate shape is unaffected.

### K4. The recovered CLI is not an end-to-end gate implementation

The current gate still invokes `--score-out` and `compare --hashes` (`bench-models/nemochonk-kld.sh:509-518`); it does not pass `--score-logits` or `--follow`. In addition, the full-logits result object at `qwen4-strata-kld.py:263-269` has no top-level `metric`. The string at lines 273-279 is only fingerprint metadata, contrary to the recovery report's claim that the row's `metric` changes.

**Required fix:** wire candidate output and compare mode in the gate, add the intended top-level row `metric`, and update row-schema/README consumers. This is an integration blocker, not evidence that the underlying KLD formula is wrong.

## KLD output disk budget

At vocab 262,144 and fp32, each row is exactly **1,048,576 bytes (1 MiB)**. Each 1,024-token chunk has 511 rows and an 8-byte header.

| Shape | Rows | Logits bytes including headers | Binary units | Decimal GB | Eight independent arms |
|---|---:|---:|---:|---:|---:|
| 2 chunks | 1,022 | 1,071,644,688 | 1,022.000015 MiB / 0.99804689 GiB | 1.071644688 | 8,573,157,504 bytes |
| 8 chunks | 4,088 | 4,286,578,752 | 4,088.000061 MiB / 3.99218756 GiB | 4.286578752 | 34,292,630,016 bytes |

Existing text hashes, reference bases, logs, and other arms are additional. The candidate matrix is memmapped rather than fully materialized by `read_dump()`, but `base_chunk()` and float64 row temporaries still require substantial host RAM.

Command used:

```bash
python3 -c 'v=262144; rows=511; b=v*4; print("bytes/row",b);
for chunks in (2,8):
 n=chunks*rows; total=n*b+8*chunks; print(chunks,"chunks: rows",n,"logits_bytes",total,"MiB",total/2**20,"GiB",total/2**30,"decimal_GB",total/1e9,"8-arm bytes",total*8)'
```

# 2. Scratch/skew patch

## What checks out

- **Default-off path by inspection:** the compact cap is guarded by `nc_compact_prefill_scratch_on()` (patch lines 60-67), and skew allocation by `nc_skew_slots_on()` plus profile/budget checks (lines 80-109). With both variables unset, neither new allocator runs. This needs binary/load A/B confirmation.
- **Allocation ordering:** the cap is before `opts_.max_chunk = Tmax` and before the shown Tmax-sized allocations (`nc_engine.cu:4197-4284`), so those allocations shrink. Expert slots are computed later from `cudaMemGetInfo` (`nc_engine.cu:4770-4799`), allowing freed space to increase the uniform budget. This does not prove the companion's inventory is exhaustive or its total measured VRAM correct.
- **Linear scratch arithmetic in the companion report:** independent summation of its 55 entries gives exactly **451,008 bytes/token**, matching its declared total. That is 230,916,096 bytes (0.215057 GiB) at 512 and 1,847,328,768 bytes (1.720459 GiB) at 4096.
- **Slot-byte identity:** `ExpertBytes::total()` is the sum of packed weights and scales (`nc_engine.cu:123-130`). For the current defaults I=4096 and L=768 (`nc_config.hpp:80-84`), `nc_engine.cu:4006-4009` gives exactly **3,342,336 bytes (3.1875 MiB) per expert slot**.
- **Target GGUF placement rule:** the skew prefix sorts all expert hit counts descending (patch lines 99-105). The GGUF loader independently stable-sorts the same hot counts before placed allocation (`nc_engine.cu:2379-2390`), so its top-s model matches for the target single-GPU GGUF path.
- **MTP head identity:** the head enters `gpu_moes` with index -1 (`nc_engine.cu:4782`). The patch gives it an empty prefix and keeps its uniform share (patch lines 89-99, 113-119), while including that share in both budget and initial usage.

## Blocking correctness issues

### S1. Minimum slots can exceed the budget, yet the result is installed

Patch lines 110-119 compute `budget_b` from the uniform allocation and `used_b` from `min_slots`, but never check `used_b <= budget_b`. The greedy loop is skipped when usage already exceeds budget, and lines 155-156 nevertheless assign `moe_slots = slots` and set `skew_applied=true`.

This occurs whenever `NC_SKEW_MIN_SLOTS` exceeds the uniform slots for skewable layers, including low-VRAM cases where the uniform value is below the default 16. An in-memory model of the patch with two layers, uniform=1, minimum=2, and 100 bytes/slot produced:

```text
budget=200, used=400, slots=[2,2], greedy_steps=[]
```

**Required fix:** clamp or reject an infeasible minimum, fall back to uniform when initial usage exceeds budget, and assert final `used_b <= budget_b` before installing slots or reaching elastic/physical allocation (`nc_engine.cu:4842-4849,4877-4879`). Add uniform<minimum, minimum>uniform, zero-byte, and MTP-head budget fixtures.

### S2. `NC_COMPACT_PREFILL_SCRATCH` is not allocation-only

Patch lines 60-68 overwrite `opts_.max_chunk`. That value controls much more than buffer sizes:

- Prompt step size in `nc_main.cpp:387` and the forward loop at `nc_engine.cu:5344-5348`.
- GDP, DSA, dense, and MoE compute at `nc_engine.cu:5437-5456,5465-5509`.
- GDP kernel selection through `T >= nc_gdp_wy_min_t()` at `nc_engine.cu:2722-2733`; the default threshold is 32 (`nc_engine.cu:53-65`).
- Quantization and graph paths through `chunk <= 6` at `nc_engine.cu:5413-5414,5431,5496`.
- MTP depth at `nc_engine.cu:5627-5629` and MTP batch/cache boundaries at `nc_engine.cu:5533-5551`.

Concrete source-derived examples at T=4096:

| Cap | Effect beyond allocation |
|---|---|
| 512 | Eight 512-token compute chunks; recurrence partition and MTP batch boundaries change. WY stays enabled and `chunk<=6` paths stay disabled for these full chunks. |
| 16 | Every chunk falls below the default WY threshold 32, selecting the register recurrence instead of WY. |
| 4095 | Chunks become 4095+1; the one-token remainder enters `chunk<=6` quantization/graph paths. |
| 2 | Every chunk enters `chunk<=6` paths and MTP depth is clamped to 1 by `nc_engine.cu:5629`. |

This is not proof that default cap 512 produces wrong logits. It is proof that the patch comment's allocation/matmul-only framing is incomplete and arbitrary positive caps can silently change kernel and MTP semantics.

**Required fix:** preferably separate scratch allocation capacity from compute `max_chunk`. Otherwise document the compute change explicitly, restrict caps to validated geometries, and require teacher-forced top-1/KLD plus MTP A/B before calling the switch safe. Non-multiple and remainder caps need specific tests.

## Required algorithm, reporting, and claim fixes

1. **Zero-gain and tied-gain allocation:** patch lines 121-136 have no `best_gain==0` stop and use a strict `>` comparison, so the first layer wins ties. The in-memory model produced zero-gain steps ending at slots `[4,2]` and positive-tie steps ending at `[3,1]`. Covered hits need not decrease, but slots are concentrated without a hit-rate reason and min/max receipts become misleading. Stop on zero gain and define deterministic tie behavior; test flat, zero, and tied profiles.
2. **`NC_MTP_VRAM_SLOTS` interaction:** patch lines 165-168 skip an explicitly requested MTP cap whenever skew applies. The warning is clear and the head keeps its uniform share, so this is not a silent budget increase by itself; it is still an explicit user setting being overridden. Reject the combination or implement a composed budget, then test MTP on/off, elastic on/off, and both switches together.
3. **Non-GGUF and peer scope:** the non-GGUF loader sorts only MXFP4 ids and caps actual slots to that subset (`nc_engine.cu:1821-1835`), while skew prefix sums cover all `num_experts`. Peer-resident coverage is also absent from the receipt. The target GGUF single-GPU calculation is consistent, but the general covered-hit claim needs eligible-expert/peer accounting or an explicit fallback.
4. **Uniform load summary:** `nc_engine.cu:4864-4868` records the first trunk layer's slot count and lines 4994-5000 print it like a uniform `% slots/MoE`. That is misleading after skew. Report min/mean/max and mark the allocation nonuniform.
5. **Unsupported slot-gain arithmetic:** the exact slot size is 3,342,336 bytes. The companion report's approximate 2.05→0.32 GiB reduction frees about 1.73 GiB, implying **19.85 slots/layer across 28 layers**, not +24. +24 would require **2.091796875 GiB**. The patch's separate +17-23 claim is also not derived from a single consistent budget. Correct the comments and report measured `cudaMemGetInfo`/slot counts rather than presenting these as established gains.
6. **Comment terminology:** patch lines 29-34 say "proportionally" but implement greedy marginal hits-per-byte, not proportional allocation. The compact comments at lines 7-13 also omit recurrence, quantization, graph, and MTP effects.

Commands used for the principal arithmetic:

```bash
python3 -c 'I=4096; L=768; elems=2*I*L; packed=elems//2; scales=elems//32; total=packed+scales; print("elements",elems,"packed",packed,"scales",scales,"total",total,"MiB",total/2**20); freed=(2.05-0.32)*2**30; print("reported reduction slots/layer",freed/28/total); print("bytes for +24 slots/layer",24*28*total,"GiB",24*28*total/2**30)'
```

Result: `total=3342336`, `MiB=3.1875`, `reported reduction slots/layer=19.84896358543417`, and `+24 GiB=2.091796875`.

## Build and GPU A/B still required (not performed in this review)

- Build each patch and the combined tree from the current dirty baseline; the recovered historical compile receipts and deleted binaries are not independent current verification.
- KLD: verify actual logits against the existing argmax, default-off text output, successful and failed writes, exact 2/8-chunk file sizes, missing/partial chunks, non-default `score_first`, and end-to-end KLD/top-1/PPL against the reference floor.
- Compact: measure actual VRAM and slots at 512/2048/4096, prefill throughput, teacher-forced top-1/KLD, remainder caps, WY/register selection, graph paths, and MTP depth/cache behavior.
- Skew: verify final bytes per GPU, actual placed experts and hit rate, zero/tied/skewed profiles, infeasible minimums, MTP-cap combinations, elastic allocation, and any supported non-GGUF/peer configurations.
- Default-off: compare load receipts, VRAM, output tokens/logits, and performance against the unpatched binary for both switches and the combined tree.

## Exact source-inspection commands

Representative commands used for the citations above:

```bash
cd <L3MS_ROOT>/vendor/strata-nemochonk-ab/src-pre
grep -R -n 'max_chunk' engine/src/nemochonk --include='*.cu' --include='*.cpp' --include='*.hpp' --include='*.cuh'
nl -ba engine/src/nemochonk/nc_main.cpp | sed -n '730,905p'
nl -ba engine/src/nemochonk/nc_engine.cu | sed -n '4180,4285p;4750,5005p;5338,5640p'
nl -ba engine/src/nemochonk/nc_kernels.cu | sed -n '1660,1700p;1870,1970p'
cd <L3MS_ROOT>
nl -ba bench-models/qwen4-strata-kld.py | sed -n '40,55p;181,191p;238,286p'
```

No build or GPU result is claimed. Both patches remain unapproved for serving or quality-gate promotion until the blocking fixes and applicable A/B checks are complete.
