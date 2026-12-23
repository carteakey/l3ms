#!<L3MS_ROOT>/.venv-comfy/bin/python
"""Offline receipts for multi-row JSONL pairing and token-identity refusals."""
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "work/l3ms/bench-models/qwen4-strata-kld.py"
RUN = ROOT / "fixtures/runs/pairing-direct"
RUN.mkdir(parents=True, exist_ok=True)
spec = importlib.util.spec_from_file_location("kld_tool", TOOL)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

base_positions = [1, 1, 1, 0, 0, 1, 0, 0]
arm_positions = [1, 0, 0, 1, 0, 1, 0, 0]
old = {"label": "older-row", "positions_top1": [0] * 8, "tokens_sha256_16": "older-digest"}
control = {"label": "control", "positions_top1": base_positions,
           "tokens_sha256_16": "digest-ok", "top1_agree": sum(base_positions) / 8}
arm = {"label": "arm", "positions_top1": arm_positions,
       "tokens_sha256_16": "digest-ok", "top1_agree": sum(arm_positions) / 8}
control_path = RUN / "control-kld.jsonl"
arm_path = RUN / "arm-kld.jsonl"
control_path.write_text(json.dumps(old) + "\n" + json.dumps(control) + "\n")
arm_path.write_text(json.dumps(old) + "\n" + json.dumps(arm) + "\n")

attached = module._attach_pairing(copy.deepcopy(arm), control_path)
assert attached["paired_label"] == "control", attached
assert attached["discordant_b"] == 2, attached
assert attached["discordant_c"] == 1, attached
assert attached["discordant_total"] == 3, attached
assert attached["paired_positions"] == 8, attached
assert attached["top1_agree_paired_delta_pp"] == -12.5, attached
assert attached["mcnemar_p_exact"] == 1.0, attached
print("PASS multi-row _attach_pairing: last row used; b=2 c=1 n=8 delta=-12.5 pp")

result = subprocess.run([sys.executable, str(TOOL), "mcnemar", str(control_path), str(arm_path)],
                        check=True, capture_output=True, text=True)
paired = json.loads(result.stdout)
assert paired["row_a"] == "control" and paired["row_b"] == "arm", paired
assert paired["discordant_b"] == 2 and paired["discordant_c"] == 1, paired
assert paired["positions"] == 8, paired
print("PASS multi-row mcnemar CLI: last rows used; b=2 c=1 n=8")

pretty_path = RUN / "pretty-control.json"
pretty_path.write_text(json.dumps(control, indent=2) + "\n")
assert module._load_last_compare_row(pretty_path)["label"] == "control"
print("PASS pretty-printed single JSON object remains accepted")

mismatch = copy.deepcopy(arm)
mismatch["tokens_sha256_16"] = "different-digest"
try:
    module._attach_pairing(mismatch, control_path)
except SystemExit as exc:
    assert "different token streams" in str(exc), exc
    print(f"PASS mismatched token digest rejected: {exc}")
else:
    raise AssertionError("mismatched token digest was accepted")

missing = copy.deepcopy(arm)
del missing["tokens_sha256_16"]
try:
    module._attach_pairing(missing, control_path)
except SystemExit as exc:
    assert "tokens_sha256_16" in str(exc), exc
    print(f"PASS missing token digest rejected: {exc}")
else:
    raise AssertionError("missing token digest was accepted")

malformed = RUN / "malformed.jsonl"
malformed.write_text(json.dumps(control) + "\n{not-json}\n")
try:
    module._load_last_compare_row(malformed)
except SystemExit as exc:
    assert ":2:" in str(exc), exc
    print(f"PASS malformed JSONL rejected with line number: {exc}")
else:
    raise AssertionError("malformed JSONL was accepted")
