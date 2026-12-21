> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/takeover-20261220/NEXT-SESSION.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# NemoChonk handoff, December 20 evening <LOCAL_TIMEZONE>

Start here on <HOST> in `<L3MS_ROOT>`. This supersedes the queue in [the earlier handoff](SUPERVISOR-HANDOFF.md), which is preserved with its original checksum. The next-session handoff, evidence and builds under .local are host-local. [Vibe worker review](VIBE-REVIEW.md) covers all worker outputs.

## Current state

The final control finished and the router was restored. Health returned OK. No benchmark or build is pending. All 12 Vibe and two Codex tasks in this takeover completed. Inbox empty at last check. No commit, push or serving change. The final control finished before the supervisor resumed and restored the router at 04:58 UTC on December 21. For future runs arrange automatic service restoration on exit.

The unmodified chonk.cpp 1.2.2 server using -lm auto averaged 21.20, 29.89 and 28.01 tok/s across stock / manual / stock runs. The batch 4096 and 4608 MiB cache recipe improved prefill to 147.21 / 402.87 / 442.68 on three 1776-token prompts. File cache varied. The Strata profile raised early VRAM hit rates but both attempts stopped at the 6 GiB cutoff during warm-up. No new decode champion or quality-qualified promotion.

## First decision

**Prioritize improving the existing hybrid split at longer prompt lengths.** Run a fresh bracket on the same isolated Strata binary at exact pp4096, then check sustained decode and quality before considering serving changes. The user wants native MXFP4, direct measurements, simple experiments, and separate reporting of decode and prefill. Skip Compact, unrelated packs and blind upgrades. Do not claim that the local port matches the official pack benchmarks.

## Evidence to retain

- [Strata experiments](../../../../../docs/nemochonk/recovery/performance-20261219/takeover-20261220/upstream-wave/README.md). Exact pp2048, chunk 256, five passes, discard two. Hybrid CPU baseline 294.97 / 281.97 tok/s. GPU shares 10% and 25% gave 379.31 and 420.63. The 25% cold pass was only 113.85. The warm improvement is 45.8% over the control midpoint. First split was 88 GPU and 264 CPU cold experts. Teacher-forced screen (local-only evidence: `.local/nemochonk-recovery/performance-20261219/takeover-20261220/upstream-wave/score25/result.json`) gave 631/1023 next-token hits versus 632 and 630 controls. No candidate KLD yet.
- Decode controls (local-only evidence: `.local/nemochonk-recovery/performance-20261219/takeover-20261220/upstream-wave/paired.log`). Reference chunk 128 / 256 / 128 gave 45.37 / 50.47 / 53.38 tok/s. Routing copy off / on / off gave 54.66 / 54.82 / 51.16. Six 384-token probes per arm after six warm-ups. No proven decode gain. Do not restart the rejected GPU miss-fetch, full pinning or direct-read work.
- [Upstream release receipts](upstream-wave/vanilla/README.md). Strata 0.1.88 ncx refuses the AtomicChat GGUF. The separate vanilla GGUF target built from v0.2.36 reached 42.49 tok/s decode under the lean 2K configuration. The 6K prefill test used different settings. Both default upstream launches exceeded available host memory under the 6 GiB cutoff. The historical pinned chonk.cpp 854.77 tok/s result processed 4325 tokens with only 1553 MiB available at minimum. It is not a safe control.
- [Local chonk.cpp build](upstream-wave/chonk-mmq/README.md). All 380 steps finished, binaries hashed. This is a local patched tree at e5d71b5, separate from the tested upstream release 1.2.2. No new kernel performance claim.

## Reproduction details

1. Check current Git status, router, RAM, governor, GPU clients and `orcherd status` again. The checkout started on main at dec3d57 with unrelated edits. Preserve them. Use the repository GPU handoff and inference-optimisation instructions. The user authorized GPU work and modest RAM flexibility. The lowest cutoff used was 6 GiB in the vanilla trials only. Keep the 12 GiB floor for the hybrid tests, performance governor and one holder of /tmp/inference-hillclimb.lock. Restore the prior service state afterward.
2. In upstream-wave (local-only evidence: `.local/nemochonk-recovery/performance-20261219/takeover-20261220/upstream-wave`) inspect hybrid.py, hybrid.log and split-src/build.log. Use the already instrumented engine SHA-256 `75d19fb30013cee533c4cf9521004cf2b6cd91aa832f8e14560712047586c134`. The build includes a first-split log beyond the worker patch. Its exact source is in split-src/engine. Preserve these files and all prior results.
3. From upstream-wave run `python3 -B pp4096.py --dry-run` to inspect four plans. After the GPU handoff, run `python3 -Bu pp4096.py --execute`. This helper is dry-run verified only. It takes the exclusive lock and creates timestamped directories for a warm-up, CPU / 25% / CPU. It checks the exact 4096 prompt, ctx 4224 plan, tg1, chunk 256, profile, split receipt, RAM, PCIe probe and control drift. Capture stdout and review read_bytes in the mem logs. Repeat any win. Restore the router on exit.
4. For sustained decode compare the split binary off/on/off rather than comparing against a different build. Use identical token IDs for a teacher-forced reference repeat, candidate and KLD. The earlier direct-read driver is bound to another SHA. Neither the 7/7 smoke nor the top-1 screen clears the serving quality gate. Do not edit serving defaults based on these data.
