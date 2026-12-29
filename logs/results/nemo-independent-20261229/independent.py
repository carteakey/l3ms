"""Run from L3MS root under gpu-slot --router-down with an instrumented 0.2.44 reference."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "nemo-adastrata-qualify-20261229"))
from kld_gate import FULL_START, FULL_COUNT, LIVE_DIR, TEACHER, full_kld_metrics, run_golden


def digest(binary):
    with binary.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    if os.environ.get("L3MS_HEAVY_SLOT_HELD") != "1" or not __debug__:
        sys.exit("Use gpu-slot --router-down with assertions enabled")
    ref, candidate, output = map(Path, sys.argv[1:])
    cfg = json.loads((LIVE_DIR / "strata-nemochonk-iq3s-vision.json").read_text())
    model = cfg["args"][cfg["args"].index("--model") + 1]
    hashes = [digest(ref), digest(candidate)]
    if hashes[0] == hashes[1]:
        sys.exit("Reference must be independently built")
    print("ref, candidate sha256", *hashes, flush=True)
    truths = []
    for c in range(2):
        path = TEACHER / f"c{c}.tids.bin"
        print(path.name, digest(path), flush=True)
        ids = np.fromfile(path, np.int32)
        assert ids[0] == 4096 and len(ids) == 1 + 4096 * 65
        truths.append(ids[FULL_START + 2:FULL_START + 2 + FULL_COUNT])
    arms = [
        ("reference", ref, {}),
        ("floor", ref, {}),
        ("candidate", candidate, {}),
        ("grouped-off", candidate, {"NCX_IQ_GROUPED": "0"}),
        ("exp-i8-off", candidate, {"NCX_EXP_I8": "0"}),
    ]
    rows = []
    with tempfile.TemporaryDirectory(dir="/mnt/media/tmp", prefix="ncx-independent-") as tmp:
        for label, binary, overrides in arms:
            env = {**cfg["env"], **overrides}
            folder = run_golden(label, binary, model, "q8_0", env, TEACHER, Path(tmp), True)
            metrics = full_kld_metrics(Path(tmp) / "reference", folder, truths)
            print(label, metrics, flush=True)
            rows.append(dict(label=label, date=datetime.date.today().isoformat(),
                             profile=cfg["model_name"] if label == "candidate" else "",
                             reference="ncx 3f4f6c064 serving q8_0 + e48a72cf4 logit export",
                             engine_build=digest(binary), env=env, **metrics))
    assert hashes == [digest(ref), digest(candidate)]
    with output.open("x") as file:
        for row in rows:
            row.update(floor=rows[1]["top1_agree"], floor_kld=rows[1]["kld_mean"])
            print(json.dumps(row), file=file)
    p = rows[0]["next_acc"]
    se = (p * (1 - p) / rows[0]["positions"]) ** 0.5
    for row in rows[1:]:
        if abs(row["next_acc"] - p) > se or row["kld_mean"] >= 0.013:
            sys.exit("Review required for " + row["label"])


if __name__ == "__main__":
    main()
