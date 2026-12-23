#include <cuda_runtime.h>
#include <cstdint>
#include <cstdio>
#include <cstring>

__global__ void read_two(const uint8_t* src, uint8_t* dst) {
    dst[0] = src[0];
    dst[1] = src[1023];
}

static const char* err(cudaError_t e) { return cudaGetErrorString(e); }

int main(int argc, char** argv) {
    const bool mapped = argc > 1 && std::strcmp(argv[1], "alloc") == 0;
    constexpr size_t bytes = 4096;
    uint8_t* host = nullptr;
    const cudaError_t alloc_err = mapped
        ? cudaHostAlloc(reinterpret_cast<void**>(&host), bytes, cudaHostAllocMapped | cudaHostAllocPortable)
        : cudaMallocHost(reinterpret_cast<void**>(&host), bytes);
    if (alloc_err != cudaSuccess) {
        std::printf("mode=%s alloc_error=%s (%d)\n", mapped ? "alloc" : "malloc", err(alloc_err), (int)alloc_err);
        return 3;
    }
    for (size_t i = 0; i < bytes; ++i) host[i] = static_cast<uint8_t>(i % 251);

    cudaPointerAttributes attr{};
    const cudaError_t attr_err = cudaPointerGetAttributes(&attr, host);
    void* dev = nullptr;
    const cudaError_t gdp_err = cudaHostGetDevicePointer(&dev, host, 0);
    std::printf("mode=%s host=%p attr_error=%s (%d) type=%d devicePointer=%p hostGetDevicePointer=%p gdp_error=%s (%d) uva_identity=%s\n",
                mapped ? "alloc" : "malloc", (void*)host, err(attr_err), (int)attr_err, (int)attr.type,
                attr.devicePointer, dev, err(gdp_err), (int)gdp_err,
                (attr_err == cudaSuccess && gdp_err == cudaSuccess && attr.devicePointer == host && dev == host) ? "true" : "false");

    uint8_t* device_out = nullptr;
    uint8_t host_out[2] = {0, 0};
    const cudaError_t out_err = cudaMalloc(&device_out, 2);
    if (out_err == cudaSuccess) {
        read_two<<<1, 1>>>(host, device_out);
        const cudaError_t launch_err = cudaGetLastError();
        const cudaError_t sync_err = cudaDeviceSynchronize();
        const cudaError_t copy_err = cudaMemcpy(host_out, device_out, 2, cudaMemcpyDeviceToHost);
        const bool values_ok = host_out[0] == 0 && host_out[1] == static_cast<uint8_t>(1023 % 251);
        std::printf("mode=%s direct_read_launch=%s (%d) sync=%s (%d) copy=%s (%d) values=%u,%u values_ok=%s\n",
                    mapped ? "alloc" : "malloc", err(launch_err), (int)launch_err,
                    err(sync_err), (int)sync_err, err(copy_err), (int)copy_err,
                    host_out[0], host_out[1], values_ok ? "true" : "false");
        cudaFree(device_out);
        if (mapped) cudaFreeHost(host); else cudaFreeHost(host);
        return launch_err == cudaSuccess && sync_err == cudaSuccess && copy_err == cudaSuccess && values_ok ? 0 : 2;
    }
    std::printf("mode=%s output_alloc_error=%s (%d)\n", mapped ? "alloc" : "malloc", err(out_err), (int)out_err);
    if (mapped) cudaFreeHost(host); else cudaFreeHost(host);
    return 3;
}
