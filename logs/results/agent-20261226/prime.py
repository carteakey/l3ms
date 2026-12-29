"""Wake the host link before the test process starts. All buffers die with this process."""
import ctypes as c
import os
import time

assert os.environ.get("L3MS_HEAVY_SLOT_HELD") == "1"
cuda = c.CDLL("/opt/cuda/lib64/libcudart.so")


def call(name, *args):
    status = getattr(cuda, name)(*args)
    if status:
        raise RuntimeError((name, status))


size = 16 * 1024**2
host, device = c.c_void_p(), c.c_void_p()
call("cudaMallocHost", c.byref(host), c.c_size_t(size))
call("cudaMalloc", c.byref(device), c.c_size_t(size))
c.memset(host, 0, size)
start = time.monotonic()
while time.monotonic() - start < 0.6:
    call("cudaMemcpy", device, host, c.c_size_t(size), 1)
call("cudaFree", device)
call("cudaFreeHost", host)
