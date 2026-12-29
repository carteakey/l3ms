"""Run in the serving checkout via gpu-slot.sh run --router-down."""

import base64
import io
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import yaml
from PIL import Image

root = Path.cwd()

out = Path(sys.argv[1]).resolve()
out.mkdir()
source = yaml.safe_load((Path.home() / "services/l3ms/llama-swap.yaml").read_text())
url = "http://127.0.0.1:18080/v1/chat/completions"


def memory():
    return int(subprocess.check_output(["free", "-m"]).splitlines()[1].split()[6])


cases = [
    (
        "zebra",
        "logs/results/nemochonk-vision-128k-20261221/zebra-red.png",
        "Give the exact text and background colour.",
        ["ZEBRA-7241", "red"],
    ),
    (
        "dashboard",
        "logs/results/nemochonk-iq3s-vision-20261224/dashboard.png",
        "Give the job number, failed job name, its duration, expected and actual error numbers in that order, and the exact test name.",
        ["5831", "unit-tests", "94", "418", "503", "test_teapot_status"],
    ),
    (
        "chat",
        "docs/screenshots/l3ms-chat.png",
        "Read the exact model id, temperature, max tokens, response tokens per second, elapsed seconds and number of thought lines, in that order.",
        ["qwen4-35b-a3b", "0.8", "2048", "126.4", "3.2", "13"],
    ),
    (
        "neon",
        "docs/challenges/cyberpunk_reference.png",
        "Name the background colour and the shape of the glowing rings.",
        ["black", "circle"],
    ),
]


def ask(label, content, limit=128, want=(), target=None):
    body = {
        "model": target or tag,
        "messages": content if isinstance(content, list) else [user(content)],
        "temperature": 0,
        "seed": 42,
        "top_p": 0.95,
        "top_k": 20,
        "max_tokens": limit,
        "stream": True,
        "stream_options": {"include_usage": True},
        "reasoning_effort": "off",
        "chat_template_kwargs": {"enable_thinking": False},
    }
    req = urllib.request.Request(
        url, json.dumps(body).encode(), {"Content-Type": "application/json"}
    )
    start = time.monotonic()
    first = None
    reply = ""
    usage = {}
    with urllib.request.urlopen(req, timeout=480) as resp:
        for raw in resp:
            if not raw.startswith(b"data:") or b"[DONE]" in raw:
                continue
            data = json.loads(raw[5:])
            if data.get("error"):
                raise RuntimeError(data["error"])
            usage = data.get("usage") or usage
            delta = (data.get("choices") or [{}])[0].get("delta", {})
            if delta.get("content") or delta.get("reasoning_content"):
                first = first or time.monotonic()
                last = time.monotonic()
                reply += delta.get("content") or ""
    assert first and usage.get("completion_tokens"), (label, usage)
    row = {
        "tag": tag,
        "label": label,
        "start": round(start, 3),
        "ttft": round(first - start, 3),
        "wall": round(time.monotonic() - start, 3),
        "pt": usage["prompt_tokens"],
        "ct": usage["completion_tokens"],
        "cached": (usage.get("prompt_tokens_details") or {}).get("cached_tokens"),
        "tps": round((usage["completion_tokens"] - 1) / (last - first), 2)
        if usage["completion_tokens"] >= 32 and last - first > 0.01
        else None,
        "ok": bool(reply.strip()) and all(x.lower() in reply.lower() for x in want),
    }
    if want:
        row["answer"] = reply[:130]
    print(json.dumps(row), flush=True)
    return reply


def user(content):
    return {"role": "user", "content": content}


def prefill():
    notes = Path("logs/results/nemochonk-iq3s-strata-20261224/prompt.txt").read_text()
    for i in range(10):
        ask(
            "warm" + str(i) if i < 6 else "probe" + str(i - 6),
            f"{i}: List the integers from 1 to 500 with their squares in a table.",
            128,
        )
    for i, n in enumerate((60000, 150000, 60000)):
        prompt = f"File {i}. The key is Copperfin. Read these notes.\n" + notes[:n]
        ask(
            "notes" + str(i),
            prompt + "\nWhat key appeared at the start? Give just the key.",
            96,
            ["Copperfin"],
        )


def test():
    if tag.startswith("block"):
        return prefill()
    order = (980, 1540) if tag == "super" else (1540, 980)
    tests = [(cases[0], 1540), (cases[3], 1540)]
    for case in cases[1:3]:
        tests.extend((case, side) for side in order)
    for (name, path, prompt, expected), side in tests:
        start = time.monotonic()
        data = Path(path).read_bytes()
        if side == 980:
            with Image.open(io.BytesIO(data)) as im:
                im.thumbnail((980, 980), Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                im.save(buf, format="PNG")
                data = buf.getvalue()
        image = base64.b64encode(data).decode()
        parts = [
            {"type": "text", "text": prompt + " Answer concisely."},
            {
                "type": "image_url",
                "image_url": {"url": "data:image/png;base64," + image},
            },
        ]
        body = {
            "model": tag,
            "messages": [{"role": "user", "content": parts}],
            "temperature": 0,
            "seed": 1,
            "max_tokens": 2048,
            "stream": False,
        }
        req = urllib.request.Request(
            url, json.dumps(body).encode(), {"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=720) as response:
            data = json.load(response)
        choice = data["choices"][0]
        answer = choice["message"].get("content") or ""
        missing = [
            item
            for item in expected
            if not re.search(
                r"(?<![a-z0-9])" + re.escape(item) + r"(?![0-9])",
                answer.lower().replace("2,048", "2048"),
                re.IGNORECASE,
            )
        ]
        print(
            json.dumps(
                {
                    "tag": tag,
                    "case": name,
                    "side": side,
                    "seconds": round(time.monotonic() - start, 3),
                    "finish": choice["finish_reason"],
                    "tokens": data["usage"]["prompt_tokens"],
                    "answer": answer,
                    "missing": missing,
                }
            ),
            flush=True,
        )


def run(tag):
    folder = out / tag
    folder.mkdir()
    assert tag in ("daily", "super", "block1", "block2", "block3")
    name = "nemochonk-95b-a7b-iq3s-vision"
    cmd = source["models"][name]["cmd"]
    for key, value in source["macros"].items():
        cmd = cmd.replace("${" + key + "}", str(value))
    cmd = (
        cmd.replace("${env.L3MS_ROOT}", str(root))
        .replace("0.0.0.0", "127.0.0.1")
        .replace("--port 8089", "--port 18089")
    )
    env = ["L3MS_ROOT=" + str(root)]
    path = cmd.split("--config ")[1].split()[0]
    cfg = json.loads(Path(path).read_text())
    if tag == "block2":
        cfg["env"]["NCX_PP_CHUNK"] = "6144"
    if tag == "super":
        for key in ["exe", "cwd"]:
            cfg[key] = cfg[key].replace("strata-ncx-0244", "strata-ncx-11861")
        cfg["env"]["NCX_IMG_SUPER"] = "1"
    cfg.update(log=str(folder / "engine.log"), port=18089)
    (folder / "engine.json").write_text(json.dumps(cfg, indent=2))
    cmd = cmd.replace(path, str(folder / "engine.json"))
    spec = {"cmd": cmd, "env": env, "proxy": "http://127.0.0.1:18089"}
    path = folder / "private.yaml"
    path.write_text(
        yaml.safe_dump(
            {"healthCheckTimeout": 300, "logToStdout": "both", "models": {tag: spec}}
        )
    )
    args = ["llama-swap", "-config", str(path), "-listen", "127.0.0.1:18080"]
    subprocess.run(args + ["-validate"], check=True, stdout=sys.stderr)
    if "--validate" in sys.argv:
        return
    avail = memory()
    print(tag, avail, "MiB", file=sys.stderr, flush=True)
    need = 43000
    if avail < need:
        raise RuntimeError("RAM shortfall: " + str(need - avail))
    with (folder / "router.log").open("w") as log, (folder / "vram").open("w") as mem:
        smi = subprocess.Popen(
            [
                "nvidia-smi",
                "--query-gpu=memory.free",
                "--format=csv,noheader,nounits",
                "-lms",
                "250",
            ],
            stdout=mem,
        )
        router = subprocess.Popen(args, stdout=log, stderr=log)
        try:
            time.sleep(2)
            assert router.poll() is None
            test()
        finally:
            router.terminate()
            router.wait(timeout=100)
            smi.terminate()
            smi.wait()
            time.sleep(5)
            print(
                tag,
                "minimum free VRAM",
                min(map(int, (folder / "vram").read_text().split())),
                file=sys.stderr,
            )


if "--validate" not in sys.argv and os.environ.get("L3MS_HEAVY_SLOT_HELD") != "1":
    raise RuntimeError("GPU slot required")

failed = []
for tag in sys.argv[2:]:
    if tag == "--validate":
        continue
    try:
        run(tag)
    except (
        OSError,
        RuntimeError,
        AssertionError,
        ValueError,
        subprocess.SubprocessError,
    ) as error:
        print(tag, repr(error), file=sys.stderr, flush=True)
        failed.append(tag)
if failed:
    sys.exit("Check failed: " + str(failed))
