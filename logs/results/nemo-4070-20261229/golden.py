"""Teacher-force two fixed sequences and compare IQ3_S against itself on identical top-64 IDs."""

import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

assert os.getenv("L3MS_HEAVY_SLOT_HELD") == "1"
out = Path(sys.argv[1])
out.mkdir()
teacher = Path("/mnt/dev/kld-tmp/nemo-iq3s")
engine = Path("vendor/strata-ncx-0244")
cfg = json.loads((engine / "strata-nemochonk-iq3s-vision.json").read_text())
model = cfg["args"][cfg["args"].index("--model") + 1]
cache = {"NCX_SCRATCH_MAX": "64"}
buffer = {"NCX_TMAX": "512"}
truth = []
for i in range(2):
    ids = np.fromfile(teacher / f"c{i}.tids.bin", np.int32)
    assert ids[0] == 4096 and len(ids) == 1 + 4096 * 65
    truth.append(ids[2050:4097])
truth = np.concatenate(truth)
for name, flags in [
    ("reference", {}),
    ("floor", {}),
    ("cache", cache),
    ("buffer", buffer),
    ("paired", cache | buffer),
]:
    avail = int(subprocess.check_output(["free", "-m"]).splitlines()[1].split()[6])
    assert avail >= 43000
    print(name, avail, file=sys.stderr, flush=True)
    cmd = [
        str(engine / "build-ada/ncx"),
        "golden",
        "--model",
        model,
        "--ctx",
        "8192",
        "--kv",
        "q8_0",
        "--prompts",
        str(teacher / "prompts.json"),
        "--teacher-dir",
        str(teacher if name == "reference" else out),
        "--max-prompts",
        "2",
        "--out",
        str(out / name),
    ]
    with (out / (name + ".log")).open("x") as log:
        subprocess.run(
            cmd,
            env={**os.environ, **cfg["env"], **flags},
            check=True,
            timeout=300,
            stdout=log,
            stderr=log,
        )
    chunks = []
    for i in range(2):
        raw = np.fromfile(out / name / f"c{i}.bin", np.int32)
        assert raw[0] == 4096
        rows = raw[1:].reshape(4096, 193)
        if name == "reference":
            ids = np.fromfile(teacher / f"c{i}.tids.bin", np.int32)
            ids[4097:] = rows[:, 1:65].ravel()
            ids.tofile(out / f"c{i}.tids.bin")
        chunks.append(rows[2048:-1])
    rows = np.vstack(chunks)
    top = rows[:, 1]
    z = rows[:, :1].view(np.float32).astype(float)
    if name == "reference":
        original = top.copy()
        lp = rows[:, 65:129].view(np.float32).astype(float) - z
        continue
    q = rows[:, 129:].view(np.float32).astype(float) - z
    assert np.isfinite(q).all() and len(top) == 4094
    agreement = float(np.mean(top == original))
    if name == "floor":
        floor = agreement
    print(
        json.dumps(
            {
                "profile": "",
                "date": "2026-12-29",
                "reference": "Strata 0.2.44 IQ3_S Q8 KV",
                "label": name,
                "positions": len(top),
                "top1_agree": agreement,
                "floor": floor,
                "accuracy": float(np.mean(top == truth)),
                "ref_accuracy": float(np.mean(original == truth)),
                "kld_top64": float((np.exp(lp) * (lp - q)).sum(axis=1).mean()),
                "max_abs_logp": float(np.max(np.abs(lp - q))),
            }
        ),
        flush=True,
    )
