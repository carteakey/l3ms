#!/usr/bin/env python3
"""Isolated NemoChonk vision 128K qualification with image and retrieval gates."""
import argparse
import base64
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

if not os.getenv("NC_BENCH_NOSWAP"):
    os.execvp("systemd-run", [
        "systemd-run", "--user", "--scope", "--quiet", "-p", "MemorySwapMax=0",
        "env", "NC_BENCH_NOSWAP=1", sys.executable, "-Bu",
        str(Path(__file__).resolve()), *sys.argv[1:],
    ])

ROOT = Path("/home/kchauhan/repos/l3ms")
WORK = ROOT / ".local/nemochonk-recovery/vision-128k-20261221"
LAUNCHER = ROOT / "maintenance/nemochonk-chonk-serve.sh"
MODEL = "/mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf"
MMPROJ = "/home/kchauhan/models/AtomicChat/mmproj-NemoChonk-Nano-95B-A7B-Preview-BF16.gguf"
TEMPLATE = ROOT / "vendor/llama.cpp-chonk/models/templates/mistralai-NemoChonk.jinja"
IMAGE = WORK / "zebra-red.png"
CORPUS = (ROOT / "logs/results/qwen4-kld-20261209/corpus.txt").read_text()
IMAGE_CODE = "ZEBRA-7241"
VRAM_PASS_LIMIT_MIB = 12000
VRAM_WATCHDOG_MIB = 12100
RAM_WATCHDOG_MIB = 5120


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


def router_active():
    return subprocess.run(
        ["systemctl", "--user", "is-active", "llama-swap.service"],
        capture_output=True, text=True,
    ).stdout.strip() == "active"


def post(url, path, payload, timeout=300):
    request = urllib.request.Request(
        url + path, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def message_parts(message):
    return (message.get("content") or "", message.get("reasoning_content") or "")


def response_summary(response, elapsed):
    message = response["choices"][0]["message"]
    content, reasoning = message_parts(message)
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


def make_content(chars, code, needle_frac):
    base = (CORPUS + "\n") * (chars // max(1, len(CORPUS) + 1) + 1)
    base = base[:chars]
    cut = max(0, min(len(base), int(len(base) * needle_frac)))
    if cut > 0 and cut < len(base) and not base[cut - 1].isspace() and not base[cut].isspace():
        cut = base.rfind("\n", 0, cut)
        if cut < 0:
            cut = int(len(base) * needle_frac)
    needle = f"\nThe secret code is {code}.\n"
    question = "\nWhat is the exact secret code? Reply with only the code. Do not explain.\n"
    return base[:cut] + needle + base[cut:] + question


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", required=True)
    parser.add_argument("--target-tokens", type=int, default=22000)
    parser.add_argument("--needle-frac", type=float, default=0.5)
    parser.add_argument("--code", default="ORBIT-5529")
    parser.add_argument("--ctx", type=int, default=131072)
    parser.add_argument("--ubatch", type=int, default=512)
    parser.add_argument("--pin-layers", type=int, default=24)
    parser.add_argument("--max-tokens", type=int, default=256)
    parser.add_argument("--startup-timeout", type=int, default=300)
    parser.add_argument("--request-timeout", type=int, default=1800)
    parser.add_argument("--min-start-ram-mib", type=int, default=45000)
    parser.add_argument("--min-ram-mib", type=int, default=6144)
    args = parser.parse_args()

    assert 0.0 < args.needle_frac < 1.0
    assert 1 <= args.pin_layers <= 28
    assert args.target_tokens + args.max_tokens + 32 <= args.ctx
    assert args.max_tokens >= 256, "final-content gates require a 256-token budget"
    if router_active():
        raise RuntimeError("refusing isolated run while llama-swap.service is active")
    if gpu_mib() > 1024:
        raise RuntimeError(f"refusing isolated run with GPU already at {gpu_mib()} MiB")
    if avail_mib() < args.min_start_ram_mib:
        raise RuntimeError(
            f"refusing isolated run with only {avail_mib()} MiB MemAvailable; "
            f"need >= {args.min_start_ram_mib} MiB"
        )

    out = WORK / "runs" / args.name
    out.mkdir(parents=True, exist_ok=False)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    cmd = [
        str(LAUNCHER), "-m", MODEL,
        "--mmproj", MMPROJ, "--no-mmproj-offload",
        "--alias", "nemochonk-95b-a7b-vision",
        "--host", "127.0.0.1", "--port", str(port),
        "-ngl", "99", "--fit", "off", "-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0",
        "-np", "1", "--no-warmup", "--cache-ram", "0", "--cpu-moe",
        "-ot", r"token_embd\.weight=CPU", "-t", "10", "-tb", "16", "--jinja",
        "--chat-template-file", str(TEMPLATE), "--reasoning-effort", "low",
        "-c", str(args.ctx), "-lv", "4", "-b", "4096", "-ub", str(args.ubatch),
        "--moe-cache-mib", "4608", "--moe-cache-cpu-share", "0.00",
    ]
    env = os.environ.copy()
    for key in (
        "LLAMA_MOE_PIN_RESERVE_MIB", "LLAMA_MOE_PIN_LAYERS", "LLAMA_MOE_PIN_ORDER",
        "NEMOCHONK_PIN_MIN_MIB", "LLAMA_TARGET_GREEDY_ARGMAX", "LLAMA_DRAFT_GPU_ARGMAX",
    ):
        env.pop(key, None)
    env["NEMOCHONK_FORCE_PIN_LAYERS"] = str(args.pin_layers)

    (out / "cmd.json").write_text(json.dumps(cmd, indent=2) + "\n")
    (out / "env.json").write_text(json.dumps({
        "NEMOCHONK_FORCE_PIN_LAYERS": args.pin_layers,
        "expected_pin_reserve_mib": 6144 + 3300,
        "reserve_note": "launcher adds 3300 MiB once because --mmproj is present",
        "cache_ram": 0,
        "direct_io": 0,
        "sampling_overrides": {},
        "greedy_argmax_flags": False,
    }, indent=2) + "\n")

    cg = Path("/sys/fs/cgroup") / Path("/proc/self/cgroup").read_text().split("0::")[-1].strip().lstrip("/")
    swap_max_path = cg / "memory.swap.max"
    swap_max = swap_max_path.read_text().strip() if swap_max_path.exists() else "n/a"
    if swap_max != "0":
        raise RuntimeError(f"no-swap scope was not applied: {cg} memory.swap.max={swap_max}")

    result = {
        "name": args.name,
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "target_tokens": args.target_tokens,
        "needle_frac": args.needle_frac,
        "code": args.code,
        "ctx": args.ctx,
        "ubatch": args.ubatch,
        "pin_layers_requested": args.pin_layers,
        "pin_reserve_expected_mib": 9444,
        "max_tokens": args.max_tokens,
        "sampling_overrides": {},
        "greedy_argmax_flags": False,
        "avail_start_mib": avail_mib(),
        "gpu_start_mib": gpu_mib(),
        "cgroup": str(cg),
        "swap_max": swap_max,
        "vram_pass_limit_mib": VRAM_PASS_LIMIT_MIB,
        "min_ram_pass_mib": args.min_ram_mib,
        "image_ok": False,
        "long_ok": False,
        "context_allocated": False,
    }
    peak = [result["gpu_start_mib"]]
    minimum = [result["avail_start_mib"]]
    stop = threading.Event()
    watchdog_reason = [None]
    proc = None
    log_path = out / "server.log"
    started = time.monotonic()

    def watch():
        while not stop.is_set():
            try:
                peak[0] = max(peak[0], gpu_mib())
                minimum[0] = min(minimum[0], avail_mib())
                if proc is not None and proc.poll() is None:
                    if minimum[0] < RAM_WATCHDOG_MIB:
                        watchdog_reason[0] = f"MemAvailable below {RAM_WATCHDOG_MIB} MiB"
                        proc.kill()
                    elif peak[0] > VRAM_WATCHDOG_MIB:
                        watchdog_reason[0] = f"VRAM above {VRAM_WATCHDOG_MIB} MiB"
                        proc.kill()
            except Exception:
                pass
            time.sleep(0.5)

    try:
        with log_path.open("w") as log_file:
            proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=log_file, stderr=subprocess.STDOUT)
            thread = threading.Thread(target=watch, daemon=True)
            thread.start()
            while True:
                if proc.poll() is not None:
                    raise RuntimeError(f"server exited rc={proc.returncode}; see {log_path}")
                if time.monotonic() - started > args.startup_timeout:
                    raise TimeoutError("startup timeout")
                try:
                    with urllib.request.urlopen(url + "/health", timeout=2) as response:
                        if response.status == 200:
                            break
                except Exception:
                    time.sleep(0.5)
            result["startup_s"] = round(time.monotonic() - started, 2)
            result["vram_ready_mib"] = gpu_mib()
            result["avail_ready_mib"] = avail_mib()
            log_text = log_path.read_text(errors="replace")
            result["context_allocated"] = bool(re.search(r"n_ctx\s*=\s*" + str(args.ctx) + r"\b", log_text))
            print(
                f"READY {args.name}: startup={result['startup_s']}s "
                f"vram={result['vram_ready_mib']}MiB avail={result['avail_ready_mib']}MiB "
                f"ctx_allocated={result['context_allocated']}", flush=True,
            )

            image_bytes = IMAGE.read_bytes()
            image_b64 = base64.b64encode(image_bytes).decode("ascii")
            image_prompt = (
                "Look at this image. What exact text is written on it, and what is the background color? "
                "Reply with only two lines in this format: TEXT: <exact text> COLOR: <color>. Do not explain."
            )
            image_payload = {
                "model": "nemochonk-95b-a7b-vision",
                "messages": [{"role": "user", "content": [
                    {"type": "text", "text": image_prompt},
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image_b64}"}},
                ]}],
                "max_tokens": args.max_tokens,
                "cache_prompt": False,
            }
            (out / "image-request.json").write_text(json.dumps({
                "image": str(IMAGE), "image_sha256": hashlib.sha256(image_bytes).hexdigest(),
                "prompt": image_prompt, "max_tokens": args.max_tokens,
                "sampling_overrides": {}, "cache_prompt": False,
                "content_part_types": ["text", "image_url"],
            }, indent=2) + "\n")
            image_result = {"ok": False}
            try:
                image_started = time.monotonic()
                image_response = post(url, "/v1/chat/completions", image_payload, timeout=args.request_timeout)
                (out / "image-response.json").write_text(json.dumps(image_response, indent=2) + "\n")
                image_result = response_summary(image_response, time.monotonic() - image_started)
                image_result["expected_text"] = IMAGE_CODE
                image_result["expected_color"] = "red"
                image_result["text_in_final"] = IMAGE_CODE in image_result["final_content"]
                image_result["color_in_final"] = bool(re.search(r"\bred\b", image_result["final_content"], re.I))
                image_result["ok"] = image_result["text_in_final"] and image_result["color_in_final"]
            except Exception as error:
                image_result["error"] = repr(error)
                if isinstance(error, urllib.error.HTTPError):
                    image_result["error_body"] = error.read().decode(errors="replace")[:4000]
            result["image"] = image_result
            result["image_ok"] = bool(image_result.get("ok"))
            print(f"IMAGE ok={result['image_ok']} {json.dumps(image_result)[:1200]}", flush=True)

            def messages(content):
                return [{"role": "user", "content": content}]

            def measure(chars):
                content = make_content(chars, args.code, args.needle_frac)
                templated = post(url, "/apply-template", {"messages": messages(content)}, timeout=180)["prompt"]
                tokens = post(url, "/tokenize", {
                    "content": templated, "add_special": False, "parse_special": True,
                }, timeout=300)["tokens"]
                return content, templated, tokens

            sample = CORPUS[:20000]
            sample_n = len(post(url, "/tokenize", {
                "content": sample, "add_special": False, "parse_special": True,
            }, timeout=120)["tokens"])
            ratio = max(0.01, sample_n / max(1, len(sample)))
            lo = 1000
            hi = max(4000, int(args.target_tokens / ratio * 1.5 + 4000))
            best = None
            for _ in range(14):
                mid = (lo + hi) // 2
                content, templated, tokens = measure(mid)
                count = len(tokens)
                if count <= args.target_tokens:
                    best = (content, templated, tokens, mid)
                    lo = mid + 1
                else:
                    hi = mid - 1
                if hi < lo:
                    break
            if best is None:
                raise RuntimeError("could not construct prompt below target")
            content, templated, tokens, chars = best
            count = len(tokens)
            if count < args.target_tokens * 0.90:
                raise RuntimeError(f"prompt construction undershot: {count} < {args.target_tokens * 0.90}")
            needle_char = content.find(f"The secret code is {args.code}.")
            needle_templated_char = templated.find(f"The secret code is {args.code}")
            if needle_char < 0 or needle_templated_char < 0:
                raise RuntimeError("needle disappeared during prompt templating")
            prefix_tokens = len(post(url, "/tokenize", {
                "content": templated[:needle_templated_char], "add_special": False, "parse_special": True,
            }, timeout=300)["tokens"])
            (out / "prompt.txt").write_text(templated)
            (out / "content.txt").write_text(content)
            result.update({
                "prompt_tokens": count,
                "content_chars": chars,
                "needle_approx_token_fraction": prefix_tokens / max(1, count),
                "needle_char_offset": needle_char,
            })
            print(f"PROMPT tokens={count} needle~{result['needle_approx_token_fraction']:.4f} chars={chars}", flush=True)

            long_started = time.monotonic()
            long_response = post(url, "/v1/chat/completions", {
                "model": "nemochonk-95b-a7b-vision",
                "messages": messages(content),
                "max_tokens": args.max_tokens,
                "cache_prompt": False,
            }, timeout=args.request_timeout)
            (out / "long-response.json").write_text(json.dumps(long_response, indent=2) + "\n")
            long_result = response_summary(long_response, time.monotonic() - long_started)
            long_result["needle_in_final"] = args.code in long_result["final_content"]
            long_result["needle_in_reasoning"] = args.code in long_result["reasoning_excerpt"]
            long_result["ok"] = long_result["needle_in_final"] and count >= args.target_tokens * 0.90
            result["long"] = long_result
            result["long_ok"] = bool(long_result["ok"])
            print(
                f"LONG ok={result['long_ok']} elapsed={long_result['elapsed_s']}s "
                f"pp={long_result['prompt_per_second']} tg={long_result['predicted_per_second']} "
                f"answer={long_result['final_content'][:160]!r}", flush=True,
            )
    except Exception as error:
        result["error"] = repr(error)
        if isinstance(error, urllib.error.HTTPError):
            result["error_body"] = error.read().decode(errors="replace")[:4000]
        print(f"ERROR {args.name}: {error!r}", flush=True)
    finally:
        stop.set()
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
        result["peak_vram_mib"] = peak[0]
        result["min_ram_mib"] = minimum[0]
        result["avail_end_mib"] = avail_mib()
        result["gpu_end_mib"] = gpu_mib()
        result["watchdog_reason"] = watchdog_reason[0]
        swap_peak_path = cg / "memory.swap.peak"
        result["swap_peak"] = swap_peak_path.read_text().strip() if swap_peak_path.exists() else "n/a"
        log_text = log_path.read_text(errors="replace") if log_path.exists() else ""
        result["context_allocated"] = bool(re.search(r"n_ctx\s*=\s*" + str(args.ctx) + r"\b", log_text))
        markers = (
            "[megachonk]", "[chonk-partial-pin]", "n_ctx ", "n_ctx_seq", "n_ubatch",
            "mmproj", "borrow_create:", "warmup:", "impl:",
        )
        evidence = [line for line in log_text.splitlines() if any(marker in line for marker in markers)]
        (out / "log-evidence.txt").write_text("\n".join(evidence[-120:]) + "\n")
        result["gates"] = {
            "context_allocated": result["context_allocated"],
            "image_understanding": result["image_ok"],
            "long_context_retrieval": result["long_ok"],
            "peak_vram_below_12000_mib": result["peak_vram_mib"] < VRAM_PASS_LIMIT_MIB,
            "min_ram_at_least_6144_mib": result["min_ram_mib"] >= args.min_ram_mib,
            "scope_swap_zero": result["swap_peak"] == "0",
            "no_watchdog_kill": watchdog_reason[0] is None,
            "no_greedy_argmax": True,
        }
        result["passed"] = all(result["gates"].values()) and "error" not in result
        result["finished_utc"] = datetime.now(timezone.utc).isoformat()
        (out / "result.json").write_text(json.dumps(result, indent=2) + "\n")
        with (WORK / "ledger.jsonl").open("a") as ledger:
            ledger.write(json.dumps(result) + "\n")
        print("SUMMARY " + json.dumps(result), flush=True)

    if not result.get("passed"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
