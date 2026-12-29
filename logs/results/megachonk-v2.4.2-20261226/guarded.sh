#!/usr/bin/env bash
# guarded.sh UNIT LOG CMD... : run CMD in its own user scope on cores 0-11; freeze it while MemAvailable < 8 GB,
# stop it if its anonymous memory passes 12 GB. Writes LOG and LOG.mem.
set -u
u=$1 log=$2; shift 2
export TMPDIR=/home/kchauhan/repos/l3ms/vendor/llama.cpp-chonk-v242/build/tmp; mkdir -p "$TMPDIR"
taskset -c 0-11 nice -n 19 systemd-run --user --scope --quiet --unit="$u" "$@" >"$log" 2>&1 &
p=$!; peak=0; frozen=0; : >"$log.mem"
sleep 1
cg=/sys/fs/cgroup$(systemctl --user show -p ControlGroup --value "$u.scope")
while kill -0 $p 2>/dev/null; do
  av=$(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo)
  an=$(awk '$1=="anon"{print int($2/1048576)}' "$cg/memory.stat" 2>/dev/null || true); an=${an:-0}
  [ "$an" -gt "$peak" ] && { peak=$an; echo "$(date +%T) peak_anon=${an}MB avail=${av}MB" >>"$log.mem"; }
  if [ "$an" -gt 12288 ]; then echo "$(date +%T) OVER 12GB, stopping" >>"$log.mem"; systemctl --user stop "$u.scope"; fi
  if [ $frozen = 0 ] && [ "$av" -lt 8192 ]; then systemctl --user freeze "$u.scope"; frozen=1; echo "$(date +%T) FROZEN avail=$av" >>"$log.mem"; fi
  if [ $frozen = 1 ] && [ "$av" -gt 10240 ]; then systemctl --user thaw "$u.scope"; frozen=0; echo "$(date +%T) THAWED avail=$av" >>"$log.mem"; fi
  sleep 2
done
wait $p; rc=$?
echo "exit=$rc peak_anon=${peak}MB" >>"$log.mem"; exit $rc
