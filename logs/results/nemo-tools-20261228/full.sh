#!/usr/bin/env bash
# Run from the serving checkout inside gpu-slot.sh run --router-down.
set -euo pipefail
: "${L3MS_HEAVY_SLOT_HELD:?Use gpu-slot.sh}"
here=$(cd "$(dirname "$0")" && pwd)
out=${1:?Pass a new output directory}
mkdir "$out"
bench-models/bench-env.sh --frontmatter > "$out/env"
sed -e 's/NEMOCHONK_FORCE_PIN_LAYERS=20/NEMOCHONK_PIN_MIN_MIB=99999/' \
    -e "s/'mx':48228/'mx':55640/" "$here/../agent-20261226/run.py" > "$out/run.py"
grep -q "NEMOCHONK_PIN_MIN_MIB=99999" "$out/run.py"
grep -q "'mx':55640" "$out/run.py"
for tag in mxsplit-stress mxbase-stress mxbase1 mxsplit1 mxsplit2 mxbase2; do
    for wait_sec in {1..20}; do
        if (( $(free -m | awk 'NR==2 {print $7}') >= 55640 )); then break; fi
        sleep 1
    done
    python3 "$out/run.py" "$out/$tag" "$tag" >> "$out/results.jsonl"
    grep -m1 'allocated 28/28' "$out/$tag/$tag/server.log" >> "$out/pins"
done
