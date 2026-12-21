> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/takeover-20261220/upstream-wave/chonk-mmq/README.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Local chonk.cpp MXFP4 build, December 20

All 380 Ninja steps completed. Targets include llama-server, llama-bench and llama-perplexity. The receipt bin.sha256 uses paths relative to the adjacent vanilla directory. The local.patch snapshot represents local changes to base e5d71b5898c758d9eb3f5a1ab464c41848afb9e7 before applying the few-row MXFP4 patch (local-only evidence: `.local/nemochonk-recovery/performance-20261219/takeover-20261220/upstream-wave/mmq/fc811bad-mmq-few.cu.patch`). The build uses Release, CUDA sm_89, and the local source snapshot. CMake had no Git metadata, so use the recorded source and hashes for identification.

The compiled kernel targets small batches. The [dispatch audit](../mmq/result.md) predicts no change for single-token decode or full 128/256-token chunks. No model throughput or quality measurement has been attributed to this binary. The 1.2.2 benchmark uses the upstream release.
