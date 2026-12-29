#!/usr/bin/env bash
# Compare the actual per-engine probes without loading weights.
set -euo pipefail
: "${L3MS_HEAVY_SLOT_HELD:?GPU slot required}"
test "$L3MS_HEAVY_SLOT_HELD" = 1
repo=${1:-vendor/adastrata-integration}
tmp=$(mktemp -d)
trap 'rm -f "$tmp/probe" && rmdir "$tmp"' EXIT
{
cat <<'CPP'
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <thread>
#include <cuda_runtime.h>
using Clock = std::chrono::steady_clock;
cudaStream_t st_;
cudaStream_t cs(cudaStream_t s) { return s; }
struct Before { double probe_h2d_gbps(); };
struct After { double probe_h2d_gbps(); };
CPP
for pair in 1333c7de6:Before bff707d4d:After; do
    git -C "$repo" show "${pair%:*}:engine/src/poly/engine.cpp" |
        sed -n '/^double Engine::probe_h2d_gbps() {/,/^}/p' | sed "s/Engine::/${pair#*:}::/"
done
cat <<'CPP'
int main() {
    if (cudaStreamCreate(&st_) != cudaSuccess) return 1;
    for (int i = 0; i < 4; ++i) {
        std::this_thread::sleep_for(std::chrono::seconds(6));
        auto t = Clock::now();
        auto rate = i%2 ? After{}.probe_h2d_gbps() : Before{}.probe_h2d_gbps();
        auto elapsed = std::chrono::duration<double>(Clock::now()-t).count();
        std::printf("%s %.2f GB/s %.3f s\n", i%2 ? "after" : "before", rate, elapsed);
        std::fflush(stdout);
        if (rate <= 0) return 2;
    }
    cudaStreamDestroy(st_);
}
CPP
} | c++ -std=c++20 -O2 -x c++ -I/opt/cuda/include - -L/opt/cuda/lib64 -Wl,-rpath,/opt/cuda/lib64 -lcudart -o "$tmp/probe"
"$tmp/probe"
