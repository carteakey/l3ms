# Experimental & Legacy Maintenance Scripts (`maintenance/experimental/`)

Ad-hoc engine build scripts, superseded setup/update helpers, non-serving quant downloaders, and one-off experiment runners moved out of top-level `maintenance/`. Preserved for provenance and syntax-checked (`bash -n`) in CI. See [`../README.md`](../README.md) and [`../scripts-manifest.json`](../scripts-manifest.json).

- **Ad-hoc / Legacy Engine Builders & Installers:** `build-llama-cpp.sh`, `build-llama-cpp-cublas.sh`, `build-llama-cpp-vulkan.sh`, `build-ik-llama-cpp.sh`, `build-qwen-mtp-llama-cpp.sh`, `llama-test-pr.sh`, `install-cuda.sh`, `update-llama-stack.sh`, `setup-env.sh`, `setup-nanobot-gateway-service.sh`
- **One-Off H3 / Hardware Probes:** `run-h3-batman-isolated.sh`, `test-h3-batman.sh`, `test-h3-comfyui.py`, `mem-latency-probe.c`
- **Non-Serving / Superseded Model Downloaders:** `download-coder.sh`, `download-iq3_s.sh`, `download-inkling-2-mini.sh`, `download-nemotron-3.5-bolt.sh`
