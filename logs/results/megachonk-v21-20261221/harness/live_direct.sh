#!/usr/bin/env bash
# Run both live NemoChonk profiles with their exact llama-swap command, with llama-swap stopped.
cd /home/kchauhan/repos/l3ms; H=$PWD/.local/nemochonk-recovery/v21-20261221/gpu; export PYTHONDONTWRITEBYTECODE=1 L3MS_ROOT=/home/kchauhan/services/l3ms
trap 'kill $pid 2>/dev/null; wait $pid 2>/dev/null; systemctl --user start llama-swap.service; echo restarted' EXIT
systemctl --user stop llama-swap.service; sleep 2
run() { # profile arm [image]
  mapfile -t cmd < <(python3 -I - "$1" <<'PY'
import re,shlex,sys
s=open('/home/kchauhan/services/l3ms/llama-swap.yaml').read()
b=re.search(r'^  "'+re.escape(sys.argv[1])+r'":\n(.*?)(?=^  "|\Z)',s,re.M|re.S).group(1)
c=re.search(r'^    cmd: \|\n((?:      .*\n)+)',b,re.M).group(1).replace('${env.L3MS_ROOT}','/home/kchauhan/services/l3ms').replace('${inference_port}','8089')
print('\n'.join(shlex.split(c.replace('\\.','\\\\.'))))
PY
)
  echo "=== $1"; "${cmd[@]}" > "$H/$2.server.log" 2>&1 & pid=$!
  for _ in $(seq 120); do curl -sf -m 2 127.0.0.1:8089/health >/dev/null && break; kill -0 $pid 2>/dev/null || { echo "server died"; tail -5 "$H/$2.server.log"; return; }; sleep 1; done
  tr '\0' ' ' < /proc/$pid/cmdline | cut -c1-900; echo
  (cd "$H"; timeout 200 python3 -u live_check.py "$2" ${3:+"$3"} 2>&1 | tail -9 | cut -c1-420; timeout 120 python3 -u live_p0.py 2>&1 | tail -5)
  grep -oE 'allocated [0-9]+/[0-9]+ requested MoE layers|[0-9]+ slots' "$H/$2.server.log" | sort | uniq -c | head -4
  kill $pid; wait $pid 2>/dev/null; sleep 2
}
run nemochonk-95b-a7b p0-text
run nemochonk-95b-a7b-vision p0-vision $PWD/docs/challenges/cyberpunk_reference.png
echo DIRECT_DONE
