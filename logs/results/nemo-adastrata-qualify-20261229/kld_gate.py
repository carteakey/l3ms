#!/usr/bin/env python3
"""Full-vocabulary (262,144-token) teacher-forced KLD + ablation + live-parity gate for NemoChonk.

Must be run under maintenance/gpu-slot.sh run --router-down.
Scores:
  - Full-vocab KL(fp16_ref || arm), KLD p99, top-1 agreement, and next-token accuracy over
    1,024 positions (2 chunks x 512 positions from /mnt/dev/kld-tmp/nemo-iq3s/c{0,1}.tids.bin).
  - Live-binary top-1 & top-64 parity over all 4,094 positions against untouched
    vendor/strata-ncx-0244/build-ada/strata-nemochonk.
"""

from __future__ import annotations

import datetime
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

VOCAB = 262144
FULL_START = 2048
FULL_COUNT = 512
TEACHER = Path("/mnt/dev/kld-tmp/nemo-iq3s")
LIVE_DIR = Path("vendor/strata-ncx-0244")
DEV_BIN = Path("vendor/adastrata-integration/build-ncx/strata-nemochonk").resolve()
LIVE_BIN = (LIVE_DIR / "build-ada/strata-nemochonk").resolve()


def mem_avail_mib() -> int:
    return int(subprocess.check_output(["free", "-m"]).splitlines()[1].split()[6])


def log_softmax_chunked(x: np.ndarray, batch: int = 64) -> np.ndarray:
    out = np.empty(x.shape, dtype=np.float32)
    for i in range(0, len(x), batch):
        sub = x[i : i + batch].astype(np.float64)
        sub -= sub.max(axis=1, keepdims=True)
        lse = np.log(np.exp(sub).sum(axis=1, keepdims=True))
        out[i : i + batch] = (sub - lse).astype(np.float32)
    return out


def full_kld_metrics(ref_dir: Path, arm_dir: Path, truths_full: list[np.ndarray]) -> dict[str, float | int]:
    klds = []
    agree = 0
    nxt = 0
    n = 0
    for c in range(2):
        r = np.fromfile(ref_dir / f"c{c}.logits.f32", dtype=np.float32).reshape(-1, VOCAB)
        x = np.fromfile(arm_dir / f"c{c}.logits.f32", dtype=np.float32).reshape(-1, VOCAB)
        assert r.shape == (FULL_COUNT, VOCAB) and x.shape == (FULL_COUNT, VOCAB), (r.shape, x.shape)
        # Compute KL in batches of 32 rows in float64 to stay fast & memory-light
        for i in range(0, FULL_COUNT, 32):
            rb = r[i : i + 32].astype(np.float64)
            xb = x[i : i + 32].astype(np.float64)
            rb -= rb.max(axis=1, keepdims=True)
            xb -= xb.max(axis=1, keepdims=True)
            lr = rb - np.log(np.exp(rb).sum(axis=1, keepdims=True))
            lx = xb - np.log(np.exp(xb).sum(axis=1, keepdims=True))
            kl = (np.exp(lr) * (lr - lx)).sum(axis=1)
            assert np.isfinite(kl).all(), f"non-finite KL in chunk {c}"
            klds.append(kl)
        rp = r.argmax(axis=1)
        xp = x.argmax(axis=1)
        agree += int((rp == xp).sum())
        nxt += int((xp == truths_full[c]).sum())
        n += FULL_COUNT
    all_kl = np.concatenate(klds)
    return {
        "positions": n,
        "top1_agree": round(agree / n, 5),
        "kld_mean": round(float(all_kl.mean()), 6),
        "kld_p99": round(float(np.percentile(all_kl, 99)), 6),
        "next_acc": round(nxt / n, 5),
    }


def run_golden(
    name: str,
    binary: Path,
    model: str,
    kv: str,
    env_extra: dict[str, str],
    teacher_dir: Path,
    work_dir: Path,
    dump_full: bool,
) -> Path:
    avail = mem_avail_mib()
    print(f"[arm={name}] mem_avail={avail} MiB kv={kv} dump_full={dump_full}", file=sys.stderr, flush=True)
    assert avail >= 43000, f"RAM shortfall for {name}: {avail} MiB < 43000 MiB"
    arm_out = work_dir / name
    arm_out.mkdir(parents=True, exist_ok=True)
    env = {
        **os.environ,
        "LD_LIBRARY_PATH": "/opt/cuda/lib64"
        + (":" + os.environ["LD_LIBRARY_PATH"] if os.environ.get("LD_LIBRARY_PATH") else ""),
        **env_extra,
    }
    if dump_full:
        env["NCX_GOLDEN_FULL_LOGITS"] = "1"
        env["NCX_GOLDEN_FULL_START"] = str(FULL_START)
        env["NCX_GOLDEN_FULL_COUNT"] = str(FULL_COUNT)
    else:
        env.pop("NCX_GOLDEN_FULL_LOGITS", None)
    cmd = [
        str(binary),
        "golden",
        "--model",
        model,
        "--ctx",
        "8192",
        "--kv",
        kv,
        "--prompts",
        str(TEACHER / "prompts.json"),
        "--teacher-dir",
        str(teacher_dir),
        "--max-prompts",
        "2",
        "--out",
        str(arm_out),
    ]
    with (arm_out / "golden.log").open("w", encoding="utf-8") as log:
        subprocess.run(cmd, env=env, check=True, timeout=420, stdout=log, stderr=log)
    return arm_out


def load_top64(arm_dir: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    chunks = []
    for c in range(2):
        raw = np.fromfile(arm_dir / f"c{c}.bin", np.int32)
        assert raw[0] == 4096
        rows = raw[1:].reshape(4096, 193)
        chunks.append(rows[2048:-1])
    rows = np.vstack(chunks)
    top = rows[:, 1].copy()
    z = rows[:, :1].view(np.float32).astype(np.float64)
    lp_self = rows[:, 65:129].view(np.float32).astype(np.float64) - z
    lp_at_teach = rows[:, 129:].view(np.float32).astype(np.float64) - z
    return top, lp_self, lp_at_teach


def main() -> int:
    assert os.environ.get("L3MS_HEAVY_SLOT_HELD") == "1", "Must run under maintenance/gpu-slot.sh --router-down"
    out_dir = Path(sys.argv[1]).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    work_dir = Path("/mnt/media/tmp/nemo-kld-gate")
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    cfg = json.loads((LIVE_DIR / "strata-nemochonk-iq3s-vision.json").read_text())
    model = cfg["args"][cfg["args"].index("--model") + 1]
    base_env = dict(cfg.get("env", {}))
    dev_build = subprocess.check_output(
        ["git", "-C", "vendor/adastrata-integration", "describe", "--tags", "--always"], text=True
    ).strip()

    truths_4094 = []
    truths_full = []
    for c in range(2):
        ids = np.fromfile(TEACHER / f"c{c}.tids.bin", np.int32)
        assert ids[0] == 4096 and len(ids) == 1 + 4096 * 65
        # ids[1..4096] are the 4096 prompt token ids; token after position gi is ids[1 + gi + 1]
        truths_4094.append(ids[2050:4097])
        truths_full.append(ids[1 + FULL_START + 1 : 1 + FULL_START + 1 + FULL_COUNT])
    truth_all = np.concatenate(truths_4094)

    try:
        # 1. Untouched live strata-ncx-0244 top-64 reference across all 4,094 positions
        live_dir = run_golden("live-ncx0244-q8", LIVE_BIN, model, "q8_0", base_env, TEACHER, work_dir, dump_full=False)
        live_top, live_lp, _ = load_top64(live_dir)
        # Write teacher tids files matching live top-64 so develop-q8-served scores exact live top-64 too
        live_teach_dir = work_dir / "live-teach"
        live_teach_dir.mkdir(parents=True, exist_ok=True)
        for c in range(2):
            raw = np.fromfile(live_dir / f"c{c}.bin", np.int32)[1:].reshape(4096, 193)
            ids = np.fromfile(TEACHER / f"c{c}.tids.bin", np.int32).copy()
            ids[4097:] = raw[:, 1:65].ravel()
            ids.tofile(live_teach_dir / f"c{c}.tids.bin")

        # 2. Full-vocab FP16 KV reference on develop (same GGUF)
        fp16_ref_dir = run_golden("fp16-ref", DEV_BIN, model, "fp16", base_env, live_teach_dir, work_dir, dump_full=True)

        kld_rows: list[dict[str, object]] = []
        arms_spec = [
            ("fp16-floor", "fp16", {}, "fp16 KV rerun (noise floor)"),
            ("develop-q8-served", "q8_0", {}, "served q8_0 KV (NCX_SPEC_CPU=0, NCX_SPEC_SAMPLED=1)"),
            ("ablation-iq-grouped0", "q8_0", {"NCX_IQ_GROUPED": "0"}, "ablation: NCX_IQ_GROUPED=0"),
            ("ablation-exp-i8-0", "q8_0", {"NCX_EXP_I8": "0"}, "ablation: NCX_EXP_I8=0 (float experts)"),
        ]
        floor_top1 = None
        floor_kld = None

        # Reference self-row
        ref_self = full_kld_metrics(fp16_ref_dir, fp16_ref_dir, truths_full)
        kld_rows.append(
            {
                "label": "nemo-fp16-ref",
                "profile": "",
                "date": datetime.date.today().isoformat(),
                "reference": "adastrata develop fp16 KV, same GSQ-RCO IQ3_S GGUF",
                "metric": "ncx golden full-vocab (262,144) teacher-forced",
                "engine_build": dev_build,
                "note": "exact fp16 KV reference",
                **ref_self,
            }
        )

        for name, kv, extra_env, note in arms_spec:
            env_arm = {**base_env, **extra_env}
            arm_dir = run_golden(name, DEV_BIN, model, kv, env_arm, live_teach_dir, work_dir, dump_full=True)
            m = full_kld_metrics(fp16_ref_dir, arm_dir, truths_full)
            arm_top, _, arm_lp_at_live = load_top64(arm_dir)
            live_agree = round(float(np.mean(arm_top == live_top)), 5)
            live_kld_top64 = round(float((np.exp(live_lp) * (live_lp - arm_lp_at_live)).sum(axis=1).mean()), 6)
            live_max_abs = round(float(np.max(np.abs(live_lp - arm_lp_at_live))), 6)
            acc_4094 = round(float(np.mean(arm_top == truth_all)), 5)

            if name == "fp16-floor":
                floor_top1 = m["top1_agree"]
                floor_kld = m["kld_mean"]

            row = {
                "label": f"nemo-{name}",
                "profile": "nemochonk-95b-a7b-iq3s-vision" if name == "develop-q8-served" else "",
                "date": datetime.date.today().isoformat(),
                "reference": "adastrata develop fp16 KV, same GSQ-RCO IQ3_S GGUF",
                "metric": "ncx golden full-vocab (262,144) teacher-forced",
                "engine_build": dev_build,
                "note": note,
                **m,
                "floor": floor_top1,
                "floor_kld": floor_kld,
                "vs_live_4094_top1": live_agree,
                "vs_live_4094_kld_top64": live_kld_top64,
                "vs_live_4094_max_abs_logp": live_max_abs,
                "acc_4094": acc_4094,
            }
            kld_rows.append(row)
            print(json.dumps(row), flush=True)
            # Free 1 GiB logits dump immediately after scoring
            for f in arm_dir.glob("*.logits.f32"):
                f.unlink()

        for row in kld_rows:
            row["floor"] = floor_top1
            row["floor_kld"] = floor_kld
        (out_dir / "kld.jsonl").write_text("".join(json.dumps(r) + "\n" for r in kld_rows), encoding="utf-8")
    finally:
        if work_dir.exists():
            shutil.rmtree(work_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
