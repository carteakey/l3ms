> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/briefs/nemo-prefill-probe-static-review.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Independent static review: bounded direct-prefill probe

Seat: `nemoprefill-design`  
Mode: read-only independent code review  
Deliverable: `<L3MS_ROOT>/.local/nemochonk-recovery/performance-20261219/review/prefill-probe-static.md`

## Object

Review the actual delivered probe, not just its report:

- `<L3MS_ROOT>-wt/nemochonk-prefill-probe/engine/src/nemochonk/nc_prefill_probe.cu`
- `<L3MS_ROOT>-wt/nemochonk-prefill-probe/engine/src/nemochonk/nc_probe_sha256.hpp`
- `<L3MS_ROOT>-wt/nemochonk-prefill-probe/engine/src/nemochonk/CMakeLists.txt`
- Increment: `.local/nemochonk-recovery/performance-20261219/receipts/nemo-prefill-probe/nemo-prefill-probe-increment.patch` SHA `730f54683e3ab3fb1e162e8cd916cbb01ff850522be7d34577f584a325e8265e`
- Builder report: `receipts/nemo-prefill-probe/result.md`
- Binary: `<L3MS_ROOT>-wt/nemochonk-prefill-probe/build-prefill-probe/nc_prefill_probe` SHA `c7bbea2bcc054143ad7e41d4ee608ef8ab2bfcc84562ea583465ec7c16e485c7`

Compare against fix2's actual `upload_expert_raw_async`, `k_convert_mxfp4_raw_to_ocp`, and cold-stage loop in `<L3MS_ROOT>-wt/nemochonk-decode-port/engine/src/nemochonk/`.

## Constraints

Read only. No source edits, builds, binary execution, GPU, model, service/governor changes, commits, push, or dispatch. Write only the requested review report. Do not trust builder claims without checking source and existing receipts.

## Review questions

1. Does the probe call the exact fix2 converter with the real geometry and one launch per expert? Are direct source pointers and arena layout correct?
2. Does bounce faithfully reproduce the existing steady-state `upload_expert_raw_async` path, including host staging memcpy, H2D, converter, stream, and ring reuse? Identify any missing or extra work that would bias the comparison.
3. Audit timing: event placement, synchronization, host memcpy timing, warmup, alternating order, interleaved pairs, destination-ring reuse, component passes, median/spread math, and stop-rule behavior. Can a tie, regression, or win be trusted? Can `stopped_early` with exit 0 be mistaken for a complete pass?
4. Audit parity and bounds: every-expert comparison, exact span-end, tail canaries, device guard bands, source range checks, sentinel initialization, and error drains. Look for uninitialized reads or false parity.
5. Audit RAM accounting: pinned arena plus equal-size pageable source plus staging and device allocations. Does the 8 GiB MemAvailable check cover actual peak usage, including the 1 GiB size?
6. Audit JSON receipts and hashes: are synthetic examples unmistakably labeled, are runtime fields actually populated, and do throughput units match the bytes timed?
7. Give **GO/NO-GO for one supervisor-run GPU probe only**. List blocking defects with exact file/line citations and minimal fixes. Separate optional improvements. State explicitly what the probe will and will not prove even if GO.

The next action is one bounded GPU probe, not a model bracket. Be adversarial about measurement bias and fail-open behavior.
