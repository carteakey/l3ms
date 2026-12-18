// cuda_event_trace.cu -- LD_PRELOAD CUDA launch tracer used when Nsight Systems is
// not installed. nvtx-free: it needs no source change and no annotations, it wraps
// cudaLaunchKernel / cudaLaunchKernelExC in a cudaEvent pair and accounts the wait
// time spent inside every synchronising call.
//
// Build:
//   nvcc -O2 -std=c++17 -shared -Xcompiler -fPIC cuda_event_trace.cu -o cuda_event_trace.so -ldl -lcuda
//
// Use:
//   NC_TRACE_OUT=/tmp/trace.csv LD_PRELOAD=./cuda_event_trace.so <engine> ...
//   NC_TRACE_ARM_FILE=/tmp/arm     (optional: record nothing until this path exists)
//
// Output CSV columns:
//   kind,name,count,total_us,min_us,max_us,bytes
//   kind = kernel | memcpy_h2d | memcpy_d2h | memcpy_d2d | sync
//
// Known and documented bias: each launch costs two cudaEventRecord calls on the same
// stream (order 1-2 us each on this host), so absolute per-launch times are slightly
// inflated and very short kernels are over-weighted. Use it for relative ranking and
// for counting syncs/D2H copies, not as a replacement for nsys.
//
// The engine links libcudart.so dynamically (ldd vendor/strata-nemochonk-cand/build/
// strata-nemochonk), which is what makes symbol interposition work here.

#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include <dlfcn.h>
#include <cuda.h>
#include <cuda_runtime.h>

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <csignal>
#include <ctime>
#include <unistd.h>
#include <map>
#include <string>
#include <vector>
#include <mutex>

namespace {

struct Acc {
    long long count = 0;
    double total_us = 0.0;
    double min_us = 1e30;
    double max_us = 0.0;
    long long bytes = 0;
};

std::map<std::string, Acc> g_acc;
std::mutex g_mu;

double now_us() {
    timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec * 1e6 + ts.tv_nsec / 1e3;
}

void note(const std::string& kind, const std::string& name, double us, long long bytes) {
    std::lock_guard<std::mutex> lock(g_mu);
    Acc& a = g_acc[kind + "," + name];
    a.count += 1;
    a.total_us += us;
    if (us < a.min_us) a.min_us = us;
    if (us > a.max_us) a.max_us = us;
    a.bytes += bytes;
}

std::string kernel_name(const void* func) {
    static std::map<const void*, std::string> cache;
    static std::mutex cache_mu;
    {
        std::lock_guard<std::mutex> lock(cache_mu);
        auto it = cache.find(func);
        if (it != cache.end()) return it->second;
    }
    std::string name;
    CUfunction h = nullptr;
    if (cudaGetFuncBySymbol(&h, func) == cudaSuccess && h) {
        const char* n = nullptr;
        if (cuFuncGetName(&n, h) == CUDA_SUCCESS && n) name = n;
    }
    if (name.empty()) {
        char buf[32];
        snprintf(buf, sizeof(buf), "sym_%p", func);
        name = buf;
    }
    std::lock_guard<std::mutex> lock(cache_mu);
    cache[func] = name;
    return name;
}

// Event pool: two events per in-flight launch, harvested at the next synchronising
// call so the tracer never stalls the engine to read a timestamp.
constexpr int kPoolPairs = 4096;
struct Pair { cudaEvent_t e0, e1; bool live; std::string name; };

cudaEvent_t g_pool[kPoolPairs][2];
bool g_pool_live[kPoolPairs];
std::string g_pool_name[kPoolPairs];
bool g_pool_init = false;
std::mutex g_pool_mu;

void pool_init(bool (*real_record)(cudaEvent_t, cudaStream_t)) {
    (void)real_record;
    std::lock_guard<std::mutex> lock(g_pool_mu);
    if (g_pool_init) return;
    for (int i = 0; i < kPoolPairs; ++i) {
        cudaEventCreateWithFlags(&g_pool[i][0], cudaEventDefault);
        cudaEventCreateWithFlags(&g_pool[i][1], cudaEventDefault);
        g_pool_live[i] = false;
    }
    g_pool_init = true;
}

void harvest() {
    std::lock_guard<std::mutex> lock(g_pool_mu);
    for (int i = 0; i < kPoolPairs; ++i) {
        if (!g_pool_live[i]) continue;
        float ms = 0.0f;
        if (cudaEventQuery(g_pool[i][1]) == cudaSuccess &&
            cudaEventElapsedTime(&ms, g_pool[i][0], g_pool[i][1]) == cudaSuccess) {
            note("kernel", g_pool_name[i], ms * 1000.0, 0);
            g_pool_live[i] = false;
        }
    }
}

int take_pair() {
    std::lock_guard<std::mutex> lock(g_pool_mu);
    for (int i = 0; i < kPoolPairs; ++i)
        if (!g_pool_live[i]) return i;
    return -1;
}

void dump();

bool g_enabled = false;
bool g_init = false;
// Optional arming gate: while NC_TRACE_ARM_FILE names a path that does not exist, launches
// are not recorded. nsys.sh uses this to trace only the steady-state probes and drop the
// warm-up requests (hit rate climbs 43% -> 75% over the first requests, so a trace that
// includes warm-up does not describe the arm under test).
char g_arm_path[512] = {0};
bool g_armed_cache = false;

bool armed() {
    if (!g_arm_path[0] || g_armed_cache) return true;
    if (access(g_arm_path, F_OK) == 0) g_armed_cache = true;
    return g_armed_cache;
}
bool (*real_record)(cudaEvent_t, cudaStream_t) = nullptr;
cudaError_t (*real_stream_sync)(cudaStream_t) = nullptr;
cudaError_t (*real_device_sync)() = nullptr;

void init_once() {
    if (g_init) return;
    g_init = true;
    const char* out = getenv("NC_TRACE_OUT");
    g_enabled = out && *out;
    real_record = (bool (*)(cudaEvent_t, cudaStream_t))dlsym(RTLD_NEXT, "cudaEventRecord");
    const char* arm = getenv("NC_TRACE_ARM_FILE");
    if (arm) snprintf(g_arm_path, sizeof(g_arm_path), "%s", arm);
    real_stream_sync = (cudaError_t (*)(cudaStream_t))dlsym(RTLD_NEXT, "cudaStreamSynchronize");
    real_device_sync = (cudaError_t (*)())dlsym(RTLD_NEXT, "cudaDeviceSynchronize");
    if (g_enabled) {
        pool_init(real_record);
        // The engine is normally stopped with SIGTERM at the end of a profiling run;
        // flush the ledger there so the destructor is not the only path out.
        signal(SIGTERM, [](int) { dump(); _exit(0); });
        signal(SIGINT, [](int) { dump(); _exit(0); });
    }
}

__attribute__((destructor)) void dump() {
    const char* out = getenv("NC_TRACE_OUT");
    if (!out || !*out) return;
    harvest();
    FILE* f = fopen(out, "w");
    if (!f) return;
    fprintf(f, "kind,name,count,total_us,min_us,max_us,bytes\n");
    for (auto& kv : g_acc) {
        const Acc& a = kv.second;
        fprintf(f, "%s,%lld,%.3f,%.3f,%.3f,%lld\n", kv.first.c_str(), a.count, a.total_us,
                a.min_us, a.max_us, a.bytes);
    }
    fclose(f);
    fprintf(stderr, "[cuda_event_trace] wrote %s\n", out);
}

}  // namespace

extern "C" {

typedef cudaError_t (*launch_t)(const void*, dim3, dim3, void**, size_t, cudaStream_t);

cudaError_t cudaLaunchKernel(const void* func, dim3 grid, dim3 block, void** args, size_t shared,
                            cudaStream_t stream) {
    static launch_t real = nullptr;
    if (!real) real = (launch_t)dlsym(RTLD_NEXT, "cudaLaunchKernel");
    init_once();
    if (!g_enabled || !armed()) return real(func, grid, block, args, shared, stream);

    const int slot = take_pair();
    if (slot < 0 || !real_record) return real(func, grid, block, args, shared, stream);

    g_pool_name[slot] = kernel_name(func);
    {
        std::lock_guard<std::mutex> lock(g_pool_mu);
        g_pool_live[slot] = true;
    }
    real_record(g_pool[slot][0], stream);
    cudaError_t rc = real(func, grid, block, args, shared, stream);
    real_record(g_pool[slot][1], stream);
    return rc;
}

typedef cudaError_t (*launch_ex_t)(const cudaLaunchConfig_t*, const void*, void**);

cudaError_t cudaLaunchKernelExC(const cudaLaunchConfig_t* cfg, const void* func, void** args) {
    static launch_ex_t real = nullptr;
    if (!real) real = (launch_ex_t)dlsym(RTLD_NEXT, "cudaLaunchKernelExC");
    init_once();
    if (!g_enabled || !armed() || !real) return real(cfg, func, args);

    cudaStream_t stream = cfg ? cfg->stream : nullptr;
    const int slot = take_pair();
    if (slot < 0 || !real_record) return real(cfg, func, args);
    g_pool_name[slot] = kernel_name(func);
    {
        std::lock_guard<std::mutex> lock(g_pool_mu);
        g_pool_live[slot] = true;
    }
    real_record(g_pool[slot][0], stream);
    cudaError_t rc = real(cfg, func, args);
    real_record(g_pool[slot][1], stream);
    return rc;
}

cudaError_t cudaStreamSynchronize(cudaStream_t stream) {
    static cudaError_t (*real)(cudaStream_t) = nullptr;
    if (!real) real = (cudaError_t (*)(cudaStream_t))dlsym(RTLD_NEXT, "cudaStreamSynchronize");
    init_once();
    if (!g_enabled) return real(stream);
    const double t0 = now_us();
    cudaError_t rc = real(stream);
    const double wait = now_us() - t0;
    harvest();
    note("sync", "cudaStreamSynchronize", wait, 0);
    return rc;
}

cudaError_t cudaDeviceSynchronize() {
    static cudaError_t (*real)() = nullptr;
    if (!real) real = (cudaError_t (*)())dlsym(RTLD_NEXT, "cudaDeviceSynchronize");
    init_once();
    if (!g_enabled) return real();
    const double t0 = now_us();
    cudaError_t rc = real();
    const double wait = now_us() - t0;
    harvest();
    note("sync", "cudaDeviceSynchronize", wait, 0);
    return rc;
}

cudaError_t nc_trace_memcpy_async(void* dst, const void* src, size_t n, cudaMemcpyKind kind,
                                 cudaStream_t stream) {
    static cudaError_t (*real)(void*, const void*, size_t, cudaMemcpyKind, cudaStream_t) = nullptr;
    if (!real)
        real = (cudaError_t (*)(void*, const void*, size_t, cudaMemcpyKind, cudaStream_t))
            dlsym(RTLD_NEXT, "cudaMemcpyAsync");
    init_once();
    cudaError_t rc = real(dst, src, n, kind, stream);
    if (g_enabled && armed()) {
        const char* k = kind == cudaMemcpyHostToDevice   ? "memcpy_async_h2d"
                        : kind == cudaMemcpyDeviceToHost ? "memcpy_async_d2h"
                        : kind == cudaMemcpyDeviceToDevice ? "memcpy_async_d2d"
                                                           : "memcpy_async_other";
        note(k, "cudaMemcpyAsync", 0.0, (long long)n);
    }
    return rc;
}

cudaError_t nc_trace_memcpy_sync(void* dst, const void* src, size_t n, cudaMemcpyKind kind) {
    static cudaError_t (*real)(void*, const void*, size_t, cudaMemcpyKind) = nullptr;
    if (!real)
        real = (cudaError_t (*)(void*, const void*, size_t, cudaMemcpyKind))dlsym(RTLD_NEXT, "cudaMemcpy");
    init_once();
    const double t0 = now_us();
    cudaError_t rc = real(dst, src, n, kind);
    if (g_enabled && armed()) {
        const double dt = now_us() - t0;
        const char* k = kind == cudaMemcpyHostToDevice   ? "memcpy_sync_h2d_BLOCKING"
                        : kind == cudaMemcpyDeviceToHost ? "memcpy_sync_d2h_BLOCKING"
                        : kind == cudaMemcpyDeviceToDevice ? "memcpy_sync_d2d"
                                                           : "memcpy_sync_other";
        note(k, "cudaMemcpy", dt, (long long)n);
    }
    return rc;
}

}  // extern "C"

// cudaMemcpy/cudaMemcpyAsync are already defined (inline, device-side) by
// cuda_device_runtime_api.h, so a second C++ definition is rejected. Alias the
// exported dynamic symbols to our implementations instead.
asm(".globl cudaMemcpyAsync\n\t.set cudaMemcpyAsync, nc_trace_memcpy_async\n");
asm(".globl cudaMemcpy\n\t.set cudaMemcpy, nc_trace_memcpy_sync\n");
