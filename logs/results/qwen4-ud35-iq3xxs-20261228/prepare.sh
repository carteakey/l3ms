#!/usr/bin/env bash
# Build Strata files for Unsloth UD-IQ3_XXS (Dynamic v3.5) next to the download, then write the test configs.
set -euo pipefail
O="$(cd -- "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; REPO="$(cd "$O/../../.." && pwd)"
C="$REPO/vendor/strata-q4-next/components/control/0.1.90"; PY="$C/python/bin/python3.12"
M="$HOME/models/unsloth/Qwen4-35B-A3B-GGUF/UD-IQ3_XXS"; G="$M/Qwen4-35B-A3B-UD-IQ3_XXS-00001-of-00002.gguf"
S="$M/strata"; T="$S/trunk40-UD-IQ3_XXS.gguf"; mkdir -p "$S"
cd "$C"
[ -e "$T.prepared.json" ] || "$PY" tools/qwen4_split_gguf.py --gguf "$G" --out "$T"
[ -e "$S/pack/.strata-prepared.json" ] || "$PY" tools/iq_pack.py --gguf "$T" --out "$S/pack" --compat-bf16
"$PY" - "$REPO" "$O" "$S" "$T" "$G" <<'PY'
import json, os, shutil, sys
repo, out, s, t, g = sys.argv[1:]
live = f"{repo}/maintenance/configs/strata/strata-qwen4-35b-a3b-iq3xxs-df2-k8v4-vision.json"
os.makedirs(out + "/profiles", exist_ok=True)
for arm in ("cur1", "ud", "cur2"):
    c = json.load(open(live)); a = c["args"]
    def put(k, v): a[a.index(k) + 1] = v
    # The calibrated ranks say which experts are used most, a property of the model, so both quants start from the same ones.
    # Each arm gets its own copy because the engine may update it.
    put("--expert-profile", shutil.copy(a[a.index("--expert-profile") + 1], f"{out}/profiles/{arm}.bin"))
    if arm == "ud":
        put("--pack", s + "/pack"); put("--native", t); put("--native-dense-gguf", t)
        c["model_name"] = "qwen4-35b-a3b-ud35-iq3_xxs"; c["vision"]["model"] = g
        if os.path.isdir(s + "/pack/tokenizer"): c["tokenizer"] = s + "/pack/tokenizer"
    json.dump(c, open(f"{out}/cfg-{arm}.json", "w"), indent=1)
PY
ls -l "$S" "$S/pack"; head -4 "$S/pack/native_experts.txt"
