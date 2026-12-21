> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/takeover-20261220/upstream-wave/scale/inventory.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# MXFP4 UE8M0 scale-255 path inventory

Static review only. Line numbers refer to the actual dirty `vendor/strata-nemochonk-ab/src-pre` baseline at HEAD `545158e5bb1efe057a134a6117883744731b8b47`, before the private candidate patch. No vendor file was modified.

## Upstream evidence

- `gh api repos/Niko1221/Strata/commits/7a89b57843a2` resolved to `7a89b57843a27a9d7dfdb581e440623d81e718e3`, parent `5f988b222a662c79b8342b7a526244ac63762211`.
- The commit changes only `engine/src/nemochonk/nc_kernels.cu` (1 addition/1 deletion) and `nc_unit_test.cpp` (70 additions). The GPU change is exactly `if (e == 0 || e == 255) return 0.0f;`.
- At upstream parent `5f988b222a66`, `nc_cpu_mxfp4.cpp`, `nc_cpu_mxfp4_avx2.cpp`, and `nc_cpu_mxfp4_avx512.cpp` already treat 255 as zero in their helpers and vector-loop guards. The local baseline does not.
- The referenced main commit `b2e02b825aa89173a700b87e321d9a39ede3ac20` was also fetched with `gh api`. Its UE8M0 changes touch `engine/src/nemochonk/ncx/*`; this local baseline has no `ncx/` directory, so that commit is not directly portable here.

## Native GPU paths sharing `d_e8m0_to_f32`

| Path | Baseline locations | Scale-255 effect of the private patch |
|---|---|---|
| Shared device decoder | `nc_kernels.cu:124-127` | Changes 255 from `0x7f800000` (+inf) to `0.0f`. |
| FP8_B32 GEMV M=1 and vector M<=6 | `nc_kernels.cu:1071,1126` | Also affected because these FP8 paths share the helper; the new MXFP4 test does not directly cover them. |
| FP8_B32 BF16/F16/F32 dequant | `nc_kernels.cu:1174,1186,1198` | Also affected through the same helper. |
| MXFP4 batched W1/W2 | `nc_kernels.cu:3297,3332`; wrapper at 3342; engine calls at `nc_engine.cu:3299,3406` | Covered directly by mode 0 of the new regression. |
| MXFP4 grouped non-TC W1/W2 | `nc_kernels.cu:3388,3475`; wrapper at 4030; engine calls at `nc_engine.cu:3330,3411,3491` | Covered directly by mode 1 with `use_tc=false`. |
| MXFP4 grouped TC W1/W2 | `nc_kernels.cu:3765,3983` | Shares the helper, but is inside the local sm_120 guard and is not directly covered by the new test; not the RTX 4070 sm_89 path. |
| Dirty local device-route W1/W2 | `nc_kernels.cu:4525,4564`; wrapper at 4575; engine call at `nc_engine.cu:2843` | Additional local call sites not present in the upstream test; they inherit the helper fix but need a targeted runtime case. |
| Raw GGUF-to-OCP conversion | `nc_kernels.cu:4620-4665` | Copies scale bytes without decoding them; no change needed. |

## CPU and reference semantics

| Path | Local baseline semantics | Comparison and disposition |
|---|---|---|
| `nc_cpu_mxfp4.cpp:76-83` helper | Only `e == 0` returns zero; 255 becomes +inf. Scalar split/raw loops at 155-178 inherit this. NEON guard at 126 also checks only zero. | Upstream parent already maps 255 to zero and skips it in the NEON loop. Not changed by the exact GPU-only patch, so local CPU parity remains open. |
| `nc_cpu_mxfp4_avx2.cpp:52-59` helper | Only zero is special; 255 becomes +inf. Loop guards at 141, 184, and 216 also check only zero. | The dirty local `Raw` template uses this same helper for raw and split rows. Upstream parent has 255 guards. Not changed by the exact GPU-only patch. |
| `nc_gguf.hpp:263-267`, used at 378 | `nc_dq::e8m0_to_f32(255)` becomes +inf in `dequant_mxfp4_blk`. | Upstream parent `5f988b222a66` has the same old helper here. This reference path is outside commit `7a89b57843a2` and remains a separate consistency risk. |
| Test references at `nc_unit_test.cpp:276` and `1321` | Local lambdas also special-case only zero. | Existing randomized scales exclude 255, so current tests do not detect the discrepancy. The new test does not use these lambdas. |
| `engine/src/quant/internal.hpp:49-52` | Separate GGML-style `e8m0_to_fp32_half` mapping used by `quant/dequant.cpp`, `dot_generic.cpp`, and x86/ARM dot paths. | Not shared with native NemoChonk `d_e8m0_to_f32`; unchanged and requires separate review if 255 can occur in those formats. |
| `engine/src/quant/sk_codecs.cpp:757-764` | Separate SK MX8 decoder already maps 255 to zero; zero maps to `2^-127`. | Does not establish parity for the native MXFP4 CPU helpers above. |
| `engine/src/inkling2/cuda/ink_cuda.cuh:383-388` | Separate Inkling decoder explicitly maps 255 to zero. | Different model family, outside this patch, but consistent with the intended 255-as-zero convention. |

Local `nc_cpu_mxfp4_avx512.cpp` is absent, so there is no local AVX-512 file to patch.

## Scope consequence

The private patch intentionally preserves the exact two-file scope of upstream `7a89b57843a2`: shared GPU decoder plus focused GPU regression. It does **not** silently broaden the change into the local CPU, GGUF-reference, generic-quant, FP8-test, device-route, or TC paths. Consequently, it ports the upstream GPU behavior but does not by itself prove or achieve local CPU/GPU parity. That CPU alignment needs an explicit follow-up decision and its own regression coverage.
