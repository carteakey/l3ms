"""Maintained private-router comparison derived from adastrata-integration-20261229."""

import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import yaml

from ada_guard import check_pair

root = Path.cwd()

out = Path(sys.argv[1]).resolve()
out.mkdir()
source = yaml.safe_load((Path.home() / "services/l3ms/llama-swap.yaml").read_text())
url = "http://127.0.0.1:18080/v1/chat/completions"


def memory():
    return int(subprocess.check_output(["free", "-m"]).splitlines()[1].split()[6])


fork = Path(os.environ["ADA_DIR"]).resolve()
control = Path(os.environ["CONTROL_JSON"]).resolve(strict=True)
fixtures = Path(__file__).resolve().parents[4] / "logs/results/adastrata-integration-20261229"
names = {
    "qwen38": "qwen38-flash-next-plat",
    "inkling": "inkling-2-mini",
    "nemochonk": "nemochonk-95b-a7b-iq3s-vision",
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
    print(json.dumps(row), flush=True)
    if want and not row["ok"]:
        raise RuntimeError(f"{tag} failed {label}")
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

    if tag.startswith("nemochonk-"):
        data = (fixtures / "dashboard.png").read_bytes()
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
        ask(
            "history",
            [
                user(content),
                {"role": "assistant", "content": "unit-tests"},
                user("What was the duration in seconds?"),
            ],
            128,
            ["94"],
        )


def run(tag):
    folder = out / tag
    profile, arm = tag.split("-")
    assert arm in ("before", "candidate", "after")
    name = names[profile]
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
    assert "--host 127.0.0.1" in cmd and "--port 18089" in cmd
    cand_exp = os.environ.get("CANDIDATE_EXPERIMENT")
    subprocess.run(
        [
            sys.executable,
            str(fork / "tools/ada_profile.py"),
            profile,
            str(control),
            "--arm",
            str(folder),
        ]
        + (["--candidate"] if arm == "candidate" and not cand_exp else [])
        + (["--experiment", cand_exp] if arm == "candidate" and cand_exp else []),
        check=True,
    )
    cfg = json.loads((folder / "engine.json").read_text())
    if arm == "candidate":
        check_pair(json.loads(control.read_text()), cfg, cand_exp)
    print(tag, "executable", cfg["exe"], "env keys", sorted(cfg.get("env", {})), file=sys.stderr, flush=True)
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
    with (folder / "bench.env").open("x") as envlog:
        subprocess.run([root / "bench-models/bench-env.sh", "--frontmatter"], check=True, stdout=envlog)
    avail = memory()
    print(tag, avail, "MiB", file=sys.stderr, flush=True)
    need = 43000 if profile == "nemochonk" else 24576
    if avail < need:
        raise RuntimeError("RAM shortfall: " + str(need - avail))
    rate = float(
        subprocess.check_output([sys.executable, fixtures / "link.py"])
    )
    print(tag, "pinned H2D", rate, file=sys.stderr, flush=True)
    if rate < 20:
        raise RuntimeError("slow link")
    if os.environ.get("COLD_LINK") == "1":
        time.sleep(12)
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
            link = re.search(
                r"(?:host link|PCIe (?:H2D )?probe:?) ([0-9.]+) GB/s", trace
            )
            (folder / "link.json").write_text(
                json.dumps(
                    {"pinned": rate, "engine": float(link.group(1)) if link else None}
                )
            )
            print(tag, "link", link.group(1) if link else "unreported", file=sys.stderr)
            if link and float(link.group(1)) < 20:
                raise RuntimeError("slow link")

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
