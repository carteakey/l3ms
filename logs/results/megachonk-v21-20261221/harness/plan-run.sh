#!/bin/sh
# Served environment of maintenance/nemochonk-chonk-serve.sh (the parts that shape the graph).
# Usage: plan-run.sh n_ubatch [top] [moe_cache_MiB]; LLAMA_CHONK_INDEXER_TILE is passed through.
D=$(dirname "$(readlink -f "$0")")
export CUDA_VISIBLE_DEVICES="" LLAMA_NEMOCHONK_GDP3=compact LLAMA_NEMOCHONK_MOE_PREFETCH=1 LLAMA_CHONK_MOE_PREFETCH=1 \
    LLAMA_CHONK_GRAPH_CACHE=1 LLAMA_MOE_CACHE_FILL_CTAS=4 LLAMA_MOE_CACHE_MAX_IN_GRAPH=8 LLAMA_MOE_CACHE_BORROW=0 \
    LLAMA_MOE_PREFILL_STREAM=1 LLAMA_MOE_PREFILL_STREAM_SELECTIVE=1 LLAMA_MOE_PREFILL_STREAM_LOOKAHEAD=1
exec "$D/plan-graph" /mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf "$@"
