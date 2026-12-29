"""Measure pinned H2D bandwidth before launch for engines without a startup probe."""

import ctypes as c
import os
import time

if os.environ.get("L3MS_HEAVY_SLOT_HELD") != "1":
    raise SystemExit("GPU slot required")
cuda = c.CDLL("/opt/cuda/lib64/libcudart.so")
host = c.c_void_p()
device = c.c_void_p()
size = c.c_size_t(64 << 20)


def check(code):
    if code:
        raise RuntimeError(f"CUDA error {code}")


check(cuda.cudaMallocHost(c.byref(host), size))
check(cuda.cudaMalloc(c.byref(device), size))
c.memset(host, 1, size.value)
rates = []
deadline = time.monotonic() + 1.5
while time.monotonic() < deadline:
    check(cuda.cudaMemcpy(device, host, size, 1))
for i in range(5):
    start = time.perf_counter_ns()
    check(cuda.cudaMemcpy(device, host, size, 1))
    check(cuda.cudaDeviceSynchronize())

    rates.append(size.value / (time.perf_counter_ns() - start))
check(cuda.cudaFree(device))
check(cuda.cudaFreeHost(host))
print(round(sorted(rates)[2], 2))
