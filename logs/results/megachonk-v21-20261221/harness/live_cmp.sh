#!/usr/bin/env bash
# Run both live NemoChonk profiles with their exact llama-swap command, with llama-swap stopped.
cd /home/kchauhan/repos/l3ms; H=$PWD/.local/nemochonk-recovery/v21-20261221/gpu; export PYTHONDONTWRITEBYTECODE=1 L3MS_ROOT=/home/kchauhan/services/l3ms
trap 'kill $pid 2>/dev/null; wait $pid 2>/dev/null; systemctl --user start llama-swap.service; echo restarted' EXIT
systemctl --user stop llama-swap.service; sleep 2
run() { # profile arm image old|new pins
  export NEMOCHONK_FORCE_PIN_LAYERS=$5
  mapfile -t cmd < <(python3 -I - "$1" <<'PY'
import re,shlex,sys
s=open('/home/kchauhan/services/l3ms/llama-swap.yaml').read()
b=re.search(r'^  "'+re.escape(sys.argv[1])+r'":\n(.*?)(?=^  "|\Z)',s,re.M|re.S).group(1)
c=re.search(r'^    cmd: \|\n((?:      .*\n)+)',b,re.M).group(1).replace('${env.L3MS_ROOT}','/home/kchauhan/services/l3ms').replace('${inference_port}','8089')
print('\n'.join(shlex.split(c.replace('\\.','\\\\.'))))
PY
)
  [ -n "$5" ] || unset NEMOCHONK_FORCE_PIN_LAYERS
  if [ "$4" = v202 ]; then
    cmd[0]="$H/serve-v202.sh"
    for i in "${!cmd[@]}"; do [[ "${cmd[i]}" == *mistralai-NemoChonk.jinja ]] && cmd[i]="$H/../pr15/tree/models/templates/mistralai-NemoChonk.jinja"; done
  fi
  echo "=== $2 pins=$5"; "${cmd[@]}" > "$H/$2.server.log" 2>&1 & pid=$!
  for _ in $(seq 120); do curl -sf -m 2 127.0.0.1:8089/health >/dev/null && break; kill -0 $pid 2>/dev/null || { echo "server died"; tail -5 "$H/$2.server.log"; return; }; sleep 1; done
  grep -oE '(chonk/build|pr15/build-cuda)[^ ]*libllama.so' /proc/$pid/maps | sort -u
  (cd "$H"; timeout 200 python3 -u live_check.py "$2" ${3:+"$3"} 2>&1 | tail -9 | cut -c1-130)
  grep -oE 'allocated [0-9]+/[0-9]+ requested MoE layers|[0-9]+ slots' "$H/$2.server.log" | sort | uniq -c | head -4
  kill $pid; wait $pid 2>/dev/null; sleep 2
}
T=nemochonk-95b-a7b; I=$PWD/docs/challenges/cyberpunk_reference.png
for _ in $(seq 20); do [ "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 600 ] && break; sleep 1; done; sleep 3
A=$(awk '/^MemAvailable:/ {print int($2/1024)}' /proc/meminfo)
PT=$(( (A - 6144) / 1632 - 1 )); PV=$(( (A - 9444) / 1632 - 1 )); (( PT > 26 )) && PT=26; (( PV > 24 )) && PV=24
echo "avail=$A text pins=$PT vision pins=$PV"; (( PV >= 12 )) || { echo "not enough RAM"; exit 1; }
run $T cmp-text-live-1 "" live $PT
run $T cmp-text-v202-1 "" v202 $PT
run $T cmp-text-v202-2 "" v202 $PT
run $T cmp-text-live-2 "" live $PT
run $T-vision cmp-vision-v202 "$I" v202 $PV
run $T-vision cmp-vision-live "$I" live $PV
echo CMP_DONE
