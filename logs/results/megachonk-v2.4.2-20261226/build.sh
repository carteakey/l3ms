#!/usr/bin/env bash
# Builds chonk 2.4.2 beside the live 2.1.0, on disk, low priority. Not while a run is using the machine.
set -euo pipefail
S=/home/kchauhan/repos/l3ms/vendor/llama.cpp-chonk-v242
systemctl --user is-active -q qualms-mxfp4 && { echo "MXFP4 run is still going"; exit 1; }
opts=(-G Ninja -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=ON -DGGML_NATIVE=ON -DGGML_CUDA=ON -DCMAKE_CUDA_COMPILER=/opt/cuda/bin/nvcc
  -DCMAKE_CUDA_ARCHITECTURES=89 -DGGML_CUDA_FA=ON -DGGML_CUDA_FA_ALL_QUANTS=ON -DGGML_CUDA_COMPRESSION_MODE=size -DLLAMA_OPENSSL=ON
  -DLLAMA_BUILD_SERVER=ON -DLLAMA_BUILD_TOOLS=ON -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_UI=OFF)
cmake -S $S -B $S/build "${opts[@]}" -DLLAMA_BUILD_TESTS=OFF
taskset -c 0-11 nice -n 19 cmake --build $S/build -j 4 --target llama-server llama-perplexity llama-quantize
cmake -S $S -B $S/build-tests "${opts[@]}" -DLLAMA_BUILD_TESTS=ON
taskset -c 0-11 nice -n 19 cmake --build $S/build-tests -j 4
