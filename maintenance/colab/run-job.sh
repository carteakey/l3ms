#!/usr/bin/env bash
# Colab burst lane job runner: boot a VM (503 retry), upload one job bundle, run the command detached on
# the VM, poll it, ALWAYS bring /content/out back (also after a failure or timeout), then stop the VM.
#
# Usage:
#   maintenance/colab/run-job.sh <pro|pro2> <CPU|T4|L4|A100|G4|H100> <bundle.tar.gz> <remote_cmd> [local_out_dir]
# The command runs in /content/work (the unpacked bundle) and leaves its results in /content/out.
#
# Env: COLAB_MAX_CU       stop the job once this many CU are spent (default 10)
#      COLAB_JOB_TIMEOUT  seconds the job may run (default 14400)
#      COLAB_POLL         seconds between polls (default 30)
#      COLAB_HIGH_MEM=1   ask for the high-RAM machine (the A100 comes in more than one size)
#      COLAB_TRIES / COLAB_RETRY_WAIT   capacity retries (default 6 x 90 s)
#
# Why detached + polled: `colab exec` drops out after 30 s without output, and on 2026-11-26 a lost
# connection hung it for 1.5 h with the VM billing. Every CLI call here has its own timeout, and a timer
# inside the VM releases it even if this machine dies.
# Exit: the job's own exit code; 3 no capacity; 4 lost contact; 5 results missing or corrupt; 124 timeout; 125 CU cap.
set -uo pipefail

[[ $# -ge 4 ]] || { sed -n '2,21p' "$0" | sed 's/^# \{0,1\}//' >&2; exit 2; }
profile="$1"; gpu="$2"; bundle="$3"; remote_cmd="$4"
local_out="${5:-.local/colab-jobs/$(date +%Y%m%d-%H%M%S)}"
[[ -f "$bundle" ]] || { echo "ERROR: bundle not found: $bundle" >&2; exit 2; }

acct="$(cd -- "$(dirname -- "$0")" && pwd)/colab-acct.sh"
sess="l3ms-job-$$"
tries="${COLAB_TRIES:-6}"; wait_s="${COLAB_RETRY_WAIT:-90}"; poll="${COLAB_POLL:-30}"
job_timeout="${COLAB_JOB_TIMEOUT:-14400}"; max_cu="${COLAB_MAX_CU:-10}"
shape=(); [[ "$gpu" == CPU ]] || shape=(--gpu "$gpu")
[[ "${COLAB_HIGH_MEM:-0}" != 1 ]] || shape+=(--high-mem)

c() { local t="$1"; shift; timeout --kill-after=15 "$t" "$acct" "$profile" "$@" 2>&1 | grep -v -e '^\[colab\] \(A new version\|You can run\|Run .\(uv\|colab\)\|To silence\)' -e '^$'; return "${PIPESTATUS[0]}"; }
rpy() { local t="$1"; c "$t" exec -s "$sess" --timeout "$t"; }          # python on stdin -> VM kernel
balance() { c 60 usage | sed -n 's/^Current balance: \([0-9.]*\).*/\1/p'; }

cleanup() {
  local rc=$?; trap - EXIT
  echo "=== Stopping $sess ($profile) ==="
  local i left
  for i in 1 2 3; do c 90 stop -s "$sess" >/dev/null && break; sleep 5; done
  left="$(c 60 sessions)"
  if grep -qi "no active sessions" <<<"$left"; then echo "VM released; no active sessions."
  elif [[ -n "$left" ]] && ! grep -q "$sess" <<<"$left"; then echo "VM released. Other sessions on '$profile':"; echo "$left"
  else echo "WARNING: $sess may still be billing. Check: $acct $profile sessions" >&2; echo "$left" >&2; fi
  echo "Spent ~${spent:-0} CU at ${last_rate:-?}/h (reported balance lags: ${start_cu:-?} -> $(balance))"
  exit "$rc"
}
start_cu="$(balance)"
[[ -n "$start_cu" ]] || { echo "ERROR: cannot read the CU balance for '$profile'" >&2; exit 2; }
awk -v b="$start_cu" -v m="$max_cu" 'BEGIN{exit !(b>=m)}' || { echo "ERROR: balance $start_cu CU is below the cap of $max_cu" >&2; exit 2; }
trap cleanup EXIT; trap 'exit 130' INT; trap 'exit 143' TERM

t0=$(date +%s)
for ((i=1; ; i++)); do
  t_vm=$(date +%s)
  c 300 new -s "$sess" "${shape[@]}" | tail -3
  c 60 sessions | grep -q "$sess" && break          # `status` exits 0 even when the VM was refused
  ((i < tries)) || { echo "ERROR: no $gpu capacity after $tries tries" >&2; exit 3; }
  echo "no $gpu capacity (try $i/$tries), retrying in ${wait_s}s"; sleep "$wait_s"
done
echo "VM ready ($gpu) in $(( $(date +%s) - t0 ))s; cap $max_cu CU, ${job_timeout}s"

# The CLI moves each file as one base64 JSON blob and no directories, so both directions use 32 MB parts,
# retries and a hash check.
up="$(mktemp -d)"; split -b 32M -d -a 4 "$bundle" "$up/u"; sent=0
for f in "$up"/u*; do
  for a in 1 2 3 4; do c 300 upload -s "$sess" "$f" "content/$(basename "$f")" >/dev/null && { ((++sent)); break; }; sleep 5; done
done
parts=$(ls "$up" | wc -l); rm -rf "$up"; want="$(sha256sum "$bundle" | cut -d' ' -f1)"; got=""
for a in 1 2 3; do
  got="$(rpy 180 <<'PY'
import subprocess
print("@@UP", subprocess.check_output("cat /content/u[0-9]* > /content/job_bundle.tar.gz; sha256sum /content/job_bundle.tar.gz", shell=True, text=True).split()[0])
PY
)"; got="$(sed -n 's/^@@UP //p' <<<"$got")"; [[ "$got" == "$want" ]] && break; sleep 5
done
[[ "$got" == "$want" ]] || { echo "ERROR: upload failed ($sent of $parts parts sent)" >&2; exit 4; }
echo "Uploaded $parts part(s), hash checked"

rpy 120 <<PY || { echo "ERROR: could not start the job" >&2; exit 4; }
import base64, os, subprocess, threading, time
os.makedirs("/content/work", exist_ok=True); os.makedirs("/content/out", exist_ok=True)
subprocess.run(["tar", "-xzf", "/content/job_bundle.tar.gz", "-C", "/content/work"], check=True)
open("/content/job.cmd", "w").write(base64.b64decode("$(printf %s "$remote_cmd" | base64 -w0)").decode())
subprocess.Popen(["bash", "-c", "cd /content/work; bash -l /content/job.cmd > /content/out/job.log 2>&1; echo \$? > /content/job.rc"],
                 start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
def _release():                      # dead-man timer: frees the VM even if the client is gone
    time.sleep(${COLAB_DEADMAN:-$((job_timeout + 1800))})
    from google.colab import runtime
    runtime.unassign()
threading.Thread(target=_release, daemon=True).start()
print("@@STARTED")
PY

echo "=== Job running ==="
rc=""; seen=0; miss=0; tj=$(date +%s)
while :; do
  sleep "$poll"
  st="$(rpy 60 <<PY
import os
d = open("/content/out/job.log", "rb").read()
print(d[$seen:][-6000:].decode("utf8", "replace"))
print("@@POLL", len(d), open("/content/job.rc").read().strip() if os.path.exists("/content/job.rc") else "-")
PY
)"
  line="$(grep '^@@POLL' <<<"$st" | tail -1)"
  if [[ -z "$line" ]]; then
    ((++miss)); echo "poll failed ($miss/10)"
    ((miss < 10)) || { echo "ERROR: lost contact with the VM" >&2; rc=4; break; }
  else
    miss=0; grep -v -e '^@@POLL' -e '^$' <<<"$st"
    read -r _ seen r <<<"$line"; [[ "$r" == "-" ]] || { rc="$r"; break; }
  fi
  # The reported balance lags, so the cap also uses the account's hourly rate x VM lifetime.
  use="$(c 60 usage)"; now_cu="$(sed -n 's/^Current balance: \([0-9.]*\).*/\1/p' <<<"$use")"
  rate="$(sed -n 's/^Usage rate: \([0-9.]*\).*/\1/p' <<<"$use")"; [[ -n "$rate" ]] && last_rate="$rate"
  spent="$(awk -v a="$start_cu" -v b="${now_cu:-$start_cu}" -v r="${last_rate:-0}" -v s="$(( $(date +%s) - t_vm ))" 'BEGIN{e=r*s/3600; d=a-b; printf "%.2f", (d>e?d:e)}')"
  if awk -v x="$spent" -v m="$max_cu" 'BEGIN{exit !(x>=m)}'; then
    echo "ERROR: CU cap reached (~$spent of $max_cu CU at ${last_rate:-?}/h)" >&2; rc=125; break; fi
  (( $(date +%s) - tj < job_timeout )) || { echo "ERROR: job timeout (${job_timeout}s)" >&2; rc=124; break; }
done
echo "=== Job ended: rc=$rc after $(( $(date +%s) - tj ))s; collecting /content/out ==="

mkdir -p "$local_out"; tmp="$(mktemp -d "$local_out/.parts.XXXX")"
# Packing runs detached on the VM too: a dropped connection must not lose finished work.
sha=""; n=""
for ((a=1; a<=20; a++)); do
  man="$(rpy 60 <<'PY'
import os, subprocess
if not os.path.exists("/content/_pack.started"):
    open("/content/_pack.started", "w").close()
    subprocess.Popen(["bash", "-c", "set -e; mkdir -p /content/_parts; tar -C /content -cf /content/_out.tar out; split -b 32M -d -a 4 /content/_out.tar /content/_parts/p; "
                      "echo $(sha256sum < /content/_out.tar | cut -d' ' -f1) $(ls /content/_parts | wc -l) > /content/_pack.tmp; mv /content/_pack.tmp /content/_pack.done"],
                     start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=open("/content/_pack.err", "w"))
print("@@SHA", open("/content/_pack.done").read()) if os.path.exists("/content/_pack.done") else print("packing", open("/content/_pack.err").read()[-300:] if os.path.exists("/content/_pack.err") else "")
PY
)"
  read -r _ sha n <<<"$(grep '^@@SHA' <<<"$man")"
  [[ -n "$n" ]] && break
  echo "pack $a/20: $(grep -v '^[│╭╰]' <<<"$man" | tail -1 | cut -c1-200)"; sleep 8
done
ok=0
if [[ -n "${n:-}" ]]; then
  for ((p=0; p<n; p++)); do f="$(printf 'p%04d' "$p")"
    for a in 1 2 3 4; do c 300 download -s "$sess" "content/_parts/$f" "$tmp/$f" >/dev/null && break; sleep 3; done
  done
  cat "$tmp"/p* > "$tmp/out.tar" 2>/dev/null
  [[ "$(sha256sum "$tmp/out.tar" | cut -d' ' -f1)" == "$sha" ]] && tar -xf "$tmp/out.tar" -C "$local_out" && ok=1
fi
if ((ok)); then rm -rf "$tmp"; echo "Results: $local_out/out"
else echo "ERROR: results missing or corrupt; partial files in $tmp" >&2; [[ "$rc" == 0 ]] && rc=5; fi
exit "$rc"
