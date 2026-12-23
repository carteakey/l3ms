#!/usr/bin/env python3
"""Smoke: known-answer image through the router on the RAM-mode vision profile."""
import base64, json, re, subprocess, time, urllib.request
from pathlib import Path

KEY_TEXT = Path("/home/kchauhan/.config/systemd/user/llama-swap.service.d/api-key.conf").read_text()
KEY = re.search(r"Environment=LLAMA_SWAP_API_KEY=([^\s]+)", KEY_TEXT).group(1).strip().strip('"')
IMAGE = Path("/home/kchauhan/repos/l3ms/logs/results/nemochonk-vision-128k-20261221/zebra-red.png")
MODEL = "nemochonk-95b-a7b-vision"

def gpu_mib():
    out = subprocess.check_output(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], text=True)
    return int(out.strip().splitlines()[0])

payload = {
    "model": MODEL,
    "max_tokens": 512,
    "cache_prompt": False,
    "messages": [{"role": "user", "content": [
        {"type": "text", "text": "Look at this image. What exact text is written on it, and what is the background color? Reply with only two lines in this format: TEXT: <exact text> COLOR: <color>. Do not explain."},
        {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(IMAGE.read_bytes()).decode()}},
    ]}],
}
req = urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions",
    data=json.dumps(payload).encode(),
    headers={"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"})
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
gpu_before = gpu_mib()
t0 = time.monotonic()
with opener.open(req, timeout=280) as r:
    resp = json.load(r)
elapsed = time.monotonic() - t0
gpu_after = gpu_mib()
msg = resp["choices"][0]["message"]
content = msg.get("content") or ""
reasoning = msg.get("reasoning_content") or ""
timings = resp.get("timings", {})
print(json.dumps({
    "elapsed_s": round(elapsed, 1),
    "finish_reason": resp["choices"][0].get("finish_reason"),
    "content": content.strip()[:500],
    "reasoning_excerpt": reasoning.strip()[:600],
    "zebra_ok": "ZEBRA-7241" in content or "ZEBRA-7241" in reasoning,
    "color_ok": "red" in (content + reasoning).lower(),
    "predicted_per_second": timings.get("predicted_per_second"),
    "prompt_per_second": timings.get("prompt_per_second"),
    "prompt_n": timings.get("prompt_n"),
    "gpu_before_mib": gpu_before,
    "gpu_after_mib": gpu_after,
}, indent=2))
