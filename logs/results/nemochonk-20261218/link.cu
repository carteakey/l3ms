// Measure successive pinned H2D bursts as an idle GPU wakes up.
#include <cuda_runtime.h>
#include <algorithm>
#include <array>
#include <cstdio>
#include <cstdlib>
#include <cstring>

static void check(cudaError_t rc) {
    if (rc != cudaSuccess) {
        std::fprintf(stderr, "%s\n", cudaGetErrorString(rc));
        std::exit(1);
    }
}

int main() {
    constexpr size_t mib = 1ULL << 20;
    void *host, *device;
    check(cudaMallocHost(&host, 256 * mib));
    check(cudaMalloc(&device, 256 * mib));
    std::memset(host, 0x5a, 256 * mib);
    cudaEvent_t events[5];
    for (auto& e : events) check(cudaEventCreate(&e));

    std::puts("MiB,warmup_copies,median_GB_s,best_GB_s");
    for (int size : {16, 256}) {
        auto copy = [&] { check(cudaMemcpyAsync(device, host, size * mib, cudaMemcpyHostToDevice)); };
        for (int warm : {0, 1, 2, 4, 8, 16, 64}) {
            for (int i = 0; i < warm; ++i) copy();
            check(cudaEventRecord(events[0]));
            for (int i = 1; i <= 4; ++i) {
                copy();
                check(cudaEventRecord(events[i]));
            }
            check(cudaEventSynchronize(events[4]));
            std::array<double, 4> rates;
            for (int i = 0; i < 4; ++i) {
                float ms;
                check(cudaEventElapsedTime(&ms, events[i], events[i+1]));
                if (ms <= 0) return 1;
                rates[i] = size * mib / (ms * 1e6);
            }
            std::sort(rates.begin(), rates.end());
            std::printf("%d,%d,%.2f,%.2f\n", size, warm, (rates[1]+rates[2])/2, rates[3]);
        }
    }
    for (auto e : events) check(cudaEventDestroy(e));
    check(cudaFree(device));
    check(cudaFreeHost(host));
}
