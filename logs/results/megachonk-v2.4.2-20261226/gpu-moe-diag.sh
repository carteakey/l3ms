#!/usr/bin/env bash
# A/B of the two moe-cache test failures: ours, ours without warmup, upstream src/. diag/t is a copy of the test that masks the packed log bits.
cd /home/kchauhan/repos/l3ms/vendor/llama.cpp-chonk-v242
T="taskset -c 0-11 nice -n 19 timeout -k 5 60"
$T /home/kchauhan/repos/l3ms/vendor/llama.cpp-chonk-v242/build-tests/diag/t > /home/kchauhan/repos/l3ms/logs/results/megachonk-v2.4.2-20261226/diag-ours.log 2>&1
LLAMA_MOE_CACHE_WARMUP=0 $T /home/kchauhan/repos/l3ms/vendor/llama.cpp-chonk-v242/build-tests/diag/t > /home/kchauhan/repos/l3ms/logs/results/megachonk-v2.4.2-20261226/diag-nowarmup.log 2>&1
LD_LIBRARY_PATH=/home/kchauhan/repos/l3ms/vendor/llama.cpp-chonk-v242/build-tests/diag/lib $T /home/kchauhan/repos/l3ms/vendor/llama.cpp-chonk-v242/build-tests/diag/t > /home/kchauhan/repos/l3ms/logs/results/megachonk-v2.4.2-20261226/diag-upstream.log 2>&1
LD_LIBRARY_PATH=/home/kchauhan/repos/l3ms/vendor/llama.cpp-chonk-v242/build-tests/diag/lib $T /home/kchauhan/repos/l3ms/vendor/llama.cpp-chonk-v242/build-tests/bin/test-moe-cache-ops > /home/kchauhan/repos/l3ms/logs/results/megachonk-v2.4.2-20261226/diag-upstream-origtest.log 2>&1
LLAMA_TEST_VERBOSE=1 $T /home/kchauhan/repos/l3ms/vendor/llama.cpp-chonk-v242/build-tests/diag/t > /home/kchauhan/repos/l3ms/logs/results/megachonk-v2.4.2-20261226/diag-ours-verbose.log 2>&1
true
