#!/usr/bin/env python3
"""Live router image + long-context probe for the qualified vision 128K profile."""
import base64
import json
import re
import subprocess
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("/home/kchauhan/repos/l3ms")
WORK = ROOT / ".local/nemochonk-recovery/vision-128k-20261221"
OUT = WORK / "live"
KEY_FILE = Path("/home/kchauhan/.config/systemd/user/llama-swap.service.d/api-key.conf")
MODEL = "nemochonk-95b-a7b-vision"
IMAGE = WORK / "zebra-red.png"
IMAGE_CODE = "ZEBRA-7241"
LONG_CODE = "ORBIT-5529"
CORPUS = (ROOT / "logs/results/qwen4-kld-20261209/corpus.txt").read_text()
KEY_TEXT = KEY_FILE.read_text()
MATCH = re.search(r"Environment=LLAMA_SWAP_API_KEY=([^\s]+)", KEY_TEXT)
assert MATCH, "router API key not found"
KEY = MATCH.group(1).strip().strip('"')
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def post(path, payload, timeout=300, upstream=False):
    if upstream:
        path = f"/upstream/{MODEL}{path}"
    request = urllib.request.Request(
        "http://127.0.0.1:8080" + path,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"},
    )
    try:
        with OPENER.open(request, timeout=timeout) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        body = error.read(4000).decode(errors="replace")
        raise RuntimeError(f"HTTP {error.code} from {path}: {body}") from error


def avail_mib():
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) // 1024
    return 0


def gpu_mib():
    out = subprocess.check_output([
        "nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"
    ], text=True).strip()
    return int(out.splitlines()[0])


def make_content(chars):
    base = (CORPUS + "\n") * (chars // max(1, len(CORPUS) + 1) + 1)
    base = base[:chars]
    cut = int(len(base) * 0.5)
    if 0 < cut < len(base) and not base[cut - 1].isspace() and not base[cut].isspace():
        cut = base.rfind("\n", 0, cut)
        if cut < 0:
            cut = int(len(base) * 0.5)
    needle = f"\nThe secret code is {LONG_CODE}.\n"
    question = "\nWhat is the exact secret code? Reply with only the code. Do not explain.\n"
    return base[:cut] + needle + base[cut:] + question


def token_count(content):
    messages = [{"role": "user", "content": content}]
    templated = post("/apply-template", {"messages": messages}, timeout=180, upstream=True)["prompt"]
    tokens = post("/tokenize", {
        "content": templated, "add_special": False, "parse_special": True,
    }, timeout=300, upstream=True)["tokens"]
    return len(tokens), templated


def response_summary(response, elapsed):
    message = response["choices"][0]["message"]
    content = message.get("content") or ""
    reasoning = message.get("reasoning_content") or ""
    timings = response.get("timings", {})
    return {
        "elapsed_s": round(elapsed, 3),
        "final_content": content[:4000],
        "reasoning_excerpt": reasoning[:2000],
        "final_content_empty": not bool(content),
        "timings": timings,
        "prompt_per_second": timings.get("prompt_per_second"),
        "predicted_per_second": timings.get("predicted_per_second"),
        "prompt_n": timings.get("prompt_n"),
        "predicted_n": timings.get("predicted_n"),
        "usage": response.get("usage"),
    }


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    result = {
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "model": MODEL,
        "max_tokens": 256,
        "sampling_overrides": {},
        "greedy_argmax_flags": False,
        "avail_start_mib": avail_mib(),
        "gpu_start_mib": gpu_mib(),
        "image_ok": False,
        "long_ok": False,
    }
    minimum = [result["avail_start_mib"]]
    peak = [result["gpu_start_mib"]]
    stop = threading.Event()

    def watch():
        while not stop.is_set():
            try:
                minimum[0] = min(minimum[0], avail_mib())
                peak[0] = max(peak[0], gpu_mib())
            except Exception:
                pass
            time.sleep(0.5)

    thread = threading.Thread(target=watch, daemon=True)
    thread.start()
    try:
        image_bytes = IMAGE.read_bytes()
        image_b64 = base64.b64encode(image_bytes).decode("ascii")
        image_prompt = (
            "Look at this image. What exact text is written on it, and what is the background color? "
            "Reply with only two lines in this format: TEXT: <exact text> COLOR: <color>. Do not explain."
        )
        image_started = time.monotonic()
        image_response = post("/v1/chat/completions", {
            "model": MODEL,
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": image_prompt},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image_b64}"}},
            ]}],
            "max_tokens": 256,
            "cache_prompt": False,
        }, timeout=600)
        (OUT / "image-response.json").write_text(json.dumps(image_response, indent=2) + "\n")
        image = response_summary(image_response, time.monotonic() - image_started)
        image["text_in_final"] = IMAGE_CODE in image["final_content"]
        image["color_in_final"] = bool(re.search(r"\bred\b", image["final_content"], re.I))
        image["ok"] = image["text_in_final"] and image["color_in_final"]
        result["image"] = image
        result["image_ok"] = image["ok"]
        print(f"IMAGE ok={image['ok']} answer={image['final_content'][:160]!r}", flush=True)

        chars = 78036
        content = make_content(chars)
        tokens, templated = token_count(content)
        for _ in range(4):
            if 21112 < tokens < 24000:
                break
            chars = max(1000, int(chars * 22000 / tokens))
            content = make_content(chars)
            tokens, templated = token_count(content)
        assert 21112 < tokens < 24000, f"unexpected live prompt size: {tokens}"
        assert f"The secret code is {LONG_CODE}." in content
        assert f"The secret code is {LONG_CODE}" in templated
        (OUT / "content.txt").write_text(content)
        (OUT / "prompt.txt").write_text(templated)
        result.update({"content_chars": chars, "prompt_tokens": tokens})
        print(f"PROMPT tokens={tokens} chars={chars}", flush=True)

        long_started = time.monotonic()
        long_response = post("/v1/chat/completions", {
            "model": MODEL,
            "messages": [{"role": "user", "content": content}],
            "max_tokens": 256,
            "cache_prompt": False,
        }, timeout=600)
        (OUT / "long-response.json").write_text(json.dumps(long_response, indent=2) + "\n")
        long = response_summary(long_response, time.monotonic() - long_started)
        long["needle_in_final"] = LONG_CODE in long["final_content"]
        long["needle_in_reasoning"] = LONG_CODE in long["reasoning_excerpt"]
        long["ok"] = long["needle_in_final"]
        result["long"] = long
        result["long_ok"] = long["ok"]
        print(
            f"LONG ok={long['ok']} elapsed={long['elapsed_s']}s "
            f"pp={long['prompt_per_second']} tg={long['predicted_per_second']} "
            f"answer={long['final_content'][:160]!r}", flush=True,
        )
    except Exception as error:
        result["error"] = repr(error)
        print(f"ERROR {error!r}", flush=True)
    finally:
        stop.set()
        thread.join(timeout=2)
        result["min_ram_mib"] = minimum[0]
        result["peak_vram_mib"] = peak[0]
        result["avail_end_mib"] = avail_mib()
        result["gpu_end_mib"] = gpu_mib()
        result["gates"] = {
            "image_understanding": result["image_ok"],
            "long_context_retrieval": result["long_ok"],
            "peak_vram_below_12000_mib": result["peak_vram_mib"] < 12000,
            "min_ram_at_least_6144_mib": result["min_ram_mib"] >= 6144,
            "no_greedy_argmax": True,
        }
        result["passed"] = all(result["gates"].values()) and "error" not in result
        result["finished_utc"] = datetime.now(timezone.utc).isoformat()
        (OUT / "result.json").write_text(json.dumps(result, indent=2) + "\n")
        print("SUMMARY " + json.dumps(result), flush=True)
    if not result.get("passed"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
