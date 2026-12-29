#!/usr/bin/env bash
# GPU unit tests of chonk 2.4.2, no model. Run through gpu-slot.sh. Cores 0-11, whole stage capped at 10 minutes.
S=/home/kchauhan/repos/l3ms/vendor/llama.cpp-chonk-v242; R=/home/kchauhan/repos/l3ms/logs/results/megachonk-v2.4.2-20261226
cd "$S" || exit 1
end=$((SECONDS + 580)); fail=0; : > "$R/gpu-tests.summary"
step() { # NAME CAP CMD...
  local n=$1 cap=$2 left=$((end - SECONDS)) t=$SECONDS rc av; shift 2
  [ "$left" -lt "$cap" ] && cap=$left
  [ "$cap" -le 5 ] && { echo "$n NOT RUN (time)" >> "$R/gpu-tests.summary"; return; }
  av=$(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo)
  [ "$av" -lt 8192 ] && { echo "$n NOT RUN (MemAvailable $av MB)" >> "$R/gpu-tests.summary"; return; }
  taskset -c 0-11 nice -n 19 timeout -k 5 "$cap" "$@" > "$R/gpu-$n.log" 2>&1; rc=$?
  [ $rc = 0 ] || fail=1
  echo "$n exit=$rc secs=$((SECONDS - t))" >> "$R/gpu-tests.summary"
}
B=$S/build-tests/bin
step fa        200 $B/test-backend-ops test -b CUDA0 -o FLASH_ATTN_EXT
step norm       30 $B/test-backend-ops test -b CUDA0 -o NORM
step rmsnorm    30 $B/test-backend-ops test -b CUDA0 -o RMS_NORM
step mm        140 $B/test-backend-ops test -b CUDA0 -o MUL_MAT
step mm-smallk 140 env CHONK_MM_SMALL_K=1 $B/test-backend-ops test -b CUDA0 -o MUL_MAT
step ctest     120 ctest --test-dir $S/build-tests --output-on-failure -j 1 -R 'chonk|moe-cache'
nvidia-smi --query-gpu=memory.used --format=csv,noheader >> "$R/gpu-tests.summary"
exit $fail
