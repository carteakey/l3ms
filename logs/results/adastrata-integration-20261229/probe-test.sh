#!/usr/bin/env bash
# Compile only the measured function against deterministic CUDA and clock stubs.
set -euo pipefail
engine=${1:-vendor/adastrata-integration}/engine/src/poly/engine.cpp
tmp=$(mktemp -d)
trap 'rm -f "$tmp/probe" && rmdir "$tmp"' EXIT
{
cat <<'CPP'
#include <algorithm>
#include <cassert>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
using namespace std::chrono;
struct Clock {
  using time_point = steady_clock::time_point;
  static inline time_point t;
  static time_point now() { return t; }
};
constexpr int cudaSuccess = 0, cudaMemcpyHostToDevice = 1, st_ = 0;
int n = 0, slow = 0, fail = 0, alloc = 0;
int cs(int) { return 0; }
int cudaMalloc(void **x, size_t bytes) {
  *x = malloc(bytes);
  ++alloc;
  return 0;
}
int cudaMallocHost(void **x, size_t bytes) { return cudaMalloc(x, bytes); }
void cudaFree(void *x) {
  free(x);
  --alloc;
}
void cudaFreeHost(void *x) { cudaFree(x); }
int cudaGetLastError() { return 0; }
int cudaMemcpyAsync(void *, void *, size_t, int, int) {
  Clock::t += microseconds(++n <= slow ? 5000 : 675);
  return n == fail;
}
int cudaStreamSynchronize(int) { return 0; }
struct Engine {
  double probe_h2d_gbps();
};
CPP
sed -n '/^double Engine::probe_h2d_gbps() {/,/^}/p' "$engine"
cat <<'CPP'
int main() {
  auto check = [](const char *name, int cold, int error, int copies,
                  double minimum, double maximum) {
    n = 0;
    slow = cold;
    fail = error;
    auto start = Clock::now();
    double rate = Engine{}.probe_h2d_gbps();
    assert(alloc == 0 && n == copies && rate >= minimum && rate <= maximum);
    printf("%s PASS %d copies %.2f GB/s %.3f ms\n", name, n, rate,
           duration<double, std::milli>(Clock::now() - start).count());
  };
  check("warm", 0, 0, 4, 24, 25);
  check("wakeup", 8, 0, 9, 24, 25);
  check("slow", 1000, 0, 300, 3, 4);
  check("error", 10, 7, 7, 0, 0);
}
CPP
} | c++ -std=c++20 -Wall -Wextra -x c++ -o "$tmp/probe" -
"$tmp/probe"
