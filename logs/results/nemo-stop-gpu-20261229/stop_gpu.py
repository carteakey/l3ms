#!/usr/bin/env python3
"""Verify GPU-vision STOP cancellation and recovery on adastrata develop (strata-nemochonk).

Tests both GPU vision modes on the stdio protocol:
  1. GPU-borrowed (`--vision-mode cpu` with `NCX_VISION_BORROW=1`, the 12 GB daily serving path)
  2. Resident GPU (`--vision-mode gpu`, keeping the vision encoder resident in VRAM)

For each mode:
  - Captures stderr to prove GPU vision actually ran (`GPU-borrowed` or `GPU`, never CPU fallback).
  - Measures baseline text tokens (`ref`) and baseline single-image tokens (`img_ref`).
  - Fires STOP mid-multi-image encode (3 images, delay=0.35 s) and mid-prefill after vision encode (1 image, delay=2.5 s).
  - Asserts `stopped` finish, zero leaked errors, exact follow-up text recovery (`check() == ref`),
    and exact follow-up single-image recovery (`img_check() == img_ref`).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path


def run_mode(mode_name: str, vision_mode_flag: str, cfg: dict, exe: str, image: Path, out_dir: Path) -> dict:
    stderr_path = out_dir / f"stderr-{mode_name}.log"
    args = [
        exe,
        "--serve",
        *cfg["args"],
        "--vision",
        cfg["nemochonk_vision"],
        "--vision-mode",
        vision_mode_flag,
        "--ram-gib",
        "33.16",
        "--vram-gib",
        "11.64",
    ]
    env = {
        **os.environ,
        **cfg.get("env", {}),
        "LD_LIBRARY_PATH": "/opt/cuda/lib64" + (":" + os.environ["LD_LIBRARY_PATH"] if os.environ.get("LD_LIBRARY_PATH") else ""),
        "NCX_IMG_CACHE_MIB": "0",
        "NCX_VISION_BORROW": "1",
    }
    proc = subprocess.Popen(
        args,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    stderr_lines: list[str] = []

    def drain_stderr() -> None:
        assert proc.stderr is not None
        with stderr_path.open("w", encoding="utf-8") as f:
            for line in proc.stderr:
                stderr_lines.append(line)
                f.write(line)
                f.flush()

    t_err = threading.Thread(target=drain_stderr, daemon=True)
    t_err.start()

    def send(cmd: str) -> None:
        assert proc.stdin is not None
        print(cmd, file=proc.stdin, flush=True)

    def read_until(prefix: str) -> tuple[list[int], str]:
        assert proc.stdout is not None
        tokens: list[int] = []
        for line in proc.stdout:
            s = line.strip()
            if s.startswith("ERR"):
                raise RuntimeError(f"[{mode_name}] engine error: {s}")
            if s.startswith("T "):
                tokens.append(int(s.split()[1]))
            if s.startswith(prefix):
                print(f"[{mode_name}] {s} tokens={tokens}", flush=True)
                return tokens, s
        raise RuntimeError(f"[{mode_name}] engine exited prematurely (rc={proc.poll()})")

    results: dict[str, object] = {"mode": mode_name, "vision_mode_flag": vision_mode_flag, "exe": exe}
    try:
        _, ready_line = read_until("READY")
        results["ready"] = ready_line

        def check_text() -> list[int]:
            send("GEN 8 temperature=0 1,1000,2000,3000,4000")
            toks, _ = read_until("DONE")
            assert len(toks) == 8, f"expected 8 tokens, got {toks}"
            return toks

        def check_image() -> list[int]:
            ids = [1, 245] + [10] * 1196 + [1234, 2345]
            send(f"GEN 8 temperature=0 image={image} " + ",".join(map(str, ids)))
            toks, _ = read_until("DONE")
            assert len(toks) == 8, f"expected 8 image tokens, got {toks}"
            return toks

        ref = check_text()
        img_ref = check_image()
        results["ref_text_tokens"] = ref
        results["ref_image_tokens"] = img_ref

        cases = []
        for case_name, n_images, delay_s in [
            ("mid_multi_image_encode", 3, 0.35),
            ("mid_image_prefill", 1, 2.5),
        ]:
            ids = [1, 245] + [10] * (1196 * n_images) + [1234, 2345, 3456] * 7000
            t0 = time.monotonic()
            send(
                f"GEN 8 temperature=0 "
                + (f"image={image} " * n_images)
                + ",".join(map(str, ids))
            )
            time.sleep(delay_s)
            send("STOP")
            toks, done_line = read_until("DONE")
            elapsed = round(time.monotonic() - t0, 3)
            assert "stopped" in done_line, f"{case_name} did not stop: {done_line}"
            text_after = check_text()
            assert text_after == ref, f"{case_name} text mismatch: {text_after} != {ref}"
            img_after = check_image()
            assert img_after == img_ref, f"{case_name} image mismatch: {img_after} != {img_ref}"
            case_res = {
                "case": case_name,
                "images": n_images,
                "stop_delay_s": delay_s,
                "elapsed_s": elapsed,
                "stopped_tokens": len(toks),
                "done_line": done_line,
                "text_recovery_exact": True,
                "image_recovery_exact": True,
            }
            print(f"[{mode_name}] CASE PASS: {json.dumps(case_res)}", flush=True)
            cases.append(case_res)
        results["cases"] = cases
    finally:
        if proc.poll() is None:
            send("QUIT")
            try:
                proc.wait(timeout=60)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)
        t_err.join(timeout=5)

    stderr_text = "".join(stderr_lines)
    encodes = re.findall(r"\[ncx\] vision encode \(([^)]+)\): ([^\n]+)", stderr_text)
    fallbacks = re.findall(r"fallback to CPU.*", stderr_text)
    expected_label = "GPU-borrowed" if vision_mode_flag == "cpu" else "GPU"
    assert encodes, f"[{mode_name}] no vision encode lines in stderr!"
    assert all(m == expected_label for m, _ in encodes), f"[{mode_name}] unexpected vision encode modes: {encodes}"
    assert not fallbacks, f"[{mode_name}] unexpected CPU fallback: {fallbacks}"
    results["vision_encodes"] = [{"mode": m, "detail": d} for m, d in encodes]
    results["cpu_fallbacks"] = len(fallbacks)
    results["pass"] = True
    return results


def main() -> int:
    assert os.environ.get("L3MS_HEAVY_SLOT_HELD") == "1", "Must run under maintenance/gpu-slot.sh --router-down"
    out_dir = Path(sys.argv[1]).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    cfg = json.loads(Path("vendor/strata-ncx-0244/strata-nemochonk-iq3s-vision.json").read_text())
    exe = str(Path("vendor/adastrata-integration/build-ncx/strata-nemochonk").resolve())
    image = Path("logs/results/nemochonk-iq3s-vision-20261224/dashboard.png").resolve()
    assert Path(exe).is_file(), f"missing {exe}"
    assert image.is_file(), f"missing {image}"

    summary = []
    for mode_name, flag in [("gpu-borrowed", "cpu"), ("gpu-resident", "gpu")]:
        res = run_mode(mode_name, flag, cfg, exe, image, out_dir)
        summary.append(res)
        (out_dir / "results.jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in summary), encoding="utf-8"
        )
    print("ALL GPU VISION STOP CHECKS PASSED", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
