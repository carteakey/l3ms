#!/usr/bin/env bash
# P0-only build: KLD at both shapes, then HTTP with and without --no-chat-input-special, then images.
cd "$(dirname "$0")"
export V21_NEW=$PWD/../p0-parser/build-cuda/bin V21_PIN_LAYERS=26 V21_OVERLAP=1 PYTHONDONTWRITEBYTECODE=1 LLAMA_NEMOCHONK_PARSER=1
(cd ../p0-parser/src && LD_LIBRARY_PATH=$V21_NEW "$V21_NEW/test-chat" > ../test-chat-cuda.log 2>&1; echo "test-chat rc=$?")
python3 -u bench.py kld p0 new:1k:1024:LLAMA_NEMOCHONK_PARSER=1 new:4k:2048:LLAMA_NEMOCHONK_PARSER=1 2>&1 | grep -oE '"rc": -?[0-9]+|Mean    KLD: +[0-9.]+|Same top p: [0-9.]+'
python3 -u p0_http2.py
