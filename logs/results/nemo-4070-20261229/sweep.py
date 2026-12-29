"""Run in the serving checkout via gpu-slot.sh run --router-down."""

import base64
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import yaml

root = Path.cwd()

out = Path(sys.argv[1]).resolve()
out.mkdir()
source = yaml.safe_load((Path.home() / "services/l3ms/llama-swap.yaml").read_text())
url = "http://127.0.0.1:18080/v1/chat/completions"


def memory():
    return int(subprocess.check_output(["free", "-m"]).splitlines()[1].split()[6])


profiles = {
    "control": {},
    "repeat": {},
    "paired": {"NCX_TMAX": "512", "NCX_SCRATCH_MAX": "64"},
    "paired2": {"NCX_TMAX": "512", "NCX_SCRATCH_MAX": "64"},
    "cache": {"NCX_SCRATCH_MAX": "64"},
    "buffer": {"NCX_TMAX": "512"},
    "draft": {"NCX_DCUT": "0.35"},
    "admit": {"NCX_ADMIT_MARGIN": "1.25"},
}


def ask(label, content, limit=128, want=(), temperature=0):
    body = {
        "model": tag,
        "messages": content if isinstance(content, list) else [user(content)],
        "temperature": temperature,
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
    finish = None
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
            if data.get("choices"):
                finish = data["choices"][0].get("finish_reason") or finish
            delta = (data.get("choices") or [{}])[0].get("delta", {})
            if delta.get("content") or delta.get("reasoning_content"):
                first = first or time.monotonic()
                last = time.monotonic()
                reply += delta.get("content") or ""
    assert first and usage.get("completion_tokens"), (label, usage)
    row = {
        "tag": tag,
        "label": label,
        "finish": finish,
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
    row["digest"] = hashlib.sha256(reply.encode()).hexdigest()
    if label == "long":
        row["keyword_match"] = row["ok"]
        found = re.findall(r"(?:amber|cobalt|jade|onyx)-[0-9]{4}", reply.lower())
        row["ok"] = finish == "stop" and found == list(want)
    if want and (label != "long" or row["ok"]):
        row["answer"] = reply[:600] if label == "long" else reply[:130]
    print(json.dumps(row), flush=True)
    return reply


def user(content):
    return {"role": "user", "content": content}


def test():
    notes = Path("logs/results/nemochonk-iq3s-strata-20261224/prompt.txt").read_text()
    for i in range(6):
        ask(
            f"warm{i}",
            f"{i}: List the integers from 1 to 500 with their squares in a table.",
            128,
        )
    prompts = [
        "Write a Python LRU cache with TTL and include thorough tests.",
        "Describe the history of steam engines and the industrial revolution in 800 words.",
        "Write a detailed JSON array of 50 fictional bookstore inventory records with ISBN, price and genre.",
        "Explain how to implement a thread-safe bounded queue in Rust, with a complete example and tests.",
    ]
    if os.environ.get("LONG_CHECK") in ("1", "labels"):
        labels = os.environ["LONG_CHECK"] == "labels"
        for i, prompt in enumerate(prompts):
            ask(f"sample{i}", prompt, 384, temperature=1.0)
        rng = random.Random(7)
        codes = [
            f"{rng.choice(['amber', 'cobalt', 'jade', 'onyx'])}-{rng.randint(1000, 9999)}"
            for _ in range(8)
        ]
        text = (notes * 3)[:415000]
        size = len(text) // 8
        parts = []
        field = "paint colour for panel" if labels else "access code for vault"
        for i, code in enumerate(codes):
            mid = i * size + size // 2
            parts.append(
                text[i * size : mid]
                + f"\n\nNOTE: the {field} {i + 1} is {code}.\n\n"
                + text[mid : (i + 1) * size]
            )
        messages = [
            user(
                "".join(parts)
                + (
                    "\n\nList just the eight paint colour labels in panel order from 1 to 8. No commentary."
                    if labels
                    else "\n\nList the access code of every vault, 1 to 8."
                )
            )
        ]
        result = ask("long", messages, 1024 if labels else 512, codes)
        messages.extend(
            [
                {"role": "assistant", "content": result},
                user("Write a Python LRU cache with TTL and unit tests."),
            ]
        )
        ask("follow", messages, 384, ["class"])
        data = Path(
            "logs/results/nemochonk-iq3s-vision-20261224/dashboard.png"
        ).read_bytes()
        image = base64.b64encode(data).decode()
        content = [
            {
                "type": "text",
                "text": "Give the failed job, duration and both error numbers.",
            },
            {
                "type": "image_url",
                "image_url": {"url": "data:image/png;base64," + image},
            },
        ]
        ask("image", [user(content)], 512, ["unit-tests", "94", "418", "503"])
        ask("recovery", "What is 17 times 23? Just the number.", 96, ["391"])
        return
    for i, prompt in enumerate(prompts):
        ask(f"probe{i}", prompt, 384)
    ask(
        "notes",
        "The key is Copperfin. Read these notes.\n"
        + notes[:60000]
        + "\nWhat key appeared at the start? Give just the key.",
        96,
        ["Copperfin"],
    )


def run(tag):
    folder = out / tag
    folder.mkdir()
    assert tag in profiles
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
    assert "strata-ncx-0244" in cfg["exe"]
    cfg["env"].update(profiles[tag])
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
            trace = (folder / "engine.log").read_text()
            link = re.search(r"host link ([0-9.]+) GB/s", trace)
            assert link and float(link.group(1)) >= 20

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
