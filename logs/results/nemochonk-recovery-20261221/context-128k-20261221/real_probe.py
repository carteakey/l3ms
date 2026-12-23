#!/usr/bin/env python3
"""Real-allocation smoke probe for an isolated llama-server binary."""
import argparse
import json
import os
import selectors
import subprocess
import time
from pathlib import Path

ROOT = Path('<L3MS_ROOT>')
WORK = ROOT / '.local/nemochonk-recovery/context-128k-20261221'
MODEL = '<MEDIA_ROOT>/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf'
TEMPLATE = ROOT / 'vendor/llama.cpp-chonk/models/templates/mistralai-NemoChonk.jinja'
ENV = os.environ.copy()
ENV.update({
    'LLAMA_NEMOCHONK_GDP3': 'compact', 'LLAMA_NEMOCHONK_MOE_PREFETCH': '1',
    'LLAMA_CHONK_MOE_PREFETCH': '1', 'LLAMA_CHONK_GRAPH_CACHE': '1',
    'LLAMA_MOE_CACHE_FILL_CTAS': '4', 'LLAMA_MOE_CACHE_MAX_IN_GRAPH': '8',
    'LLAMA_MOE_CACHE_BORROW': '1', 'LLAMA_MOE_PREFILL_STREAM': '1',
    'LLAMA_MOE_PREFILL_STREAM_SELECTIVE': '1', 'LLAMA_MOE_PREFILL_STREAM_LOOKAHEAD': '1',
    'LLAMA_MOE_CACHE_WARMUP': '1', 'LLAMA_MOE_CACHE_DIRECT_IO': '0',
    'LLAMA_MOE_CACHE_STATS': '1',
})


def gpu_state():
    return subprocess.check_output([
        'nvidia-smi', '--query-gpu=memory.used,memory.free,utilization.gpu',
        '--format=csv,noheader,nounits'], text=True).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--binary', type=Path, required=True)
    ap.add_argument('--name', required=True)
    ap.add_argument('--ctx', type=int, default=131072)
    ap.add_argument('--batch', type=int, default=4096)
    ap.add_argument('--ubatch', type=int, default=512)
    ap.add_argument('--moe-mib', type=int, default=4608)
    ap.add_argument('--port', type=int, default=18300)
    ap.add_argument('--timeout', type=int, default=180)
    ap.add_argument('--extra', nargs='*', default=[])
    args = ap.parse_args()
    out = WORK / 'real-runs' / args.name
    out.mkdir(parents=True, exist_ok=True)
    log = out / 'server.log'
    cmd = [str(args.binary), '-m', MODEL, '--alias', args.name,
           '-ngl', '99', '--fit', 'off', '-fa', 'on', '-ctk', 'q8_0', '-ctv', 'q8_0',
           '-c', str(args.ctx), '-np', '1', '-b', str(args.batch), '-ub', str(args.ubatch),
           '--cpu-moe', '-ot', r'token_embd\.weight=CPU',
           '--moe-cache-mib', str(args.moe_mib), '--moe-cache-cpu-share', '0.00',
           '--reasoning-effort', 'low', '--no-warmup', '-lv', '4',
           '-t', '10', '-tb', '16', '--jinja', '--chat-template-file', str(TEMPLATE),
           '--host', '127.0.0.1', '--port', str(args.port), '--load-mode', 'none'] + args.extra
    (out / 'cmd.json').write_text(json.dumps(cmd, indent=2) + '\n')
    before = gpu_state()
    start = time.monotonic()
    with log.open('w') as fh:
        p = subprocess.Popen(cmd, cwd=ROOT, env=ENV, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, bufsize=1)
        sel = selectors.DefaultSelector(); sel.register(p.stdout, selectors.EVENT_READ)
        loaded = False; failed = False; lines = []
        try:
            while time.monotonic() - start < args.timeout:
                if p.poll() is not None:
                    failed = True; break
                if not sel.select(timeout=0.5):
                    continue
                line = p.stdout.readline()
                if not line:
                    continue
                fh.write(line); fh.flush(); lines.append(line)
                if 'model loaded' in line or 'listening on' in line:
                    loaded = True
                    break
                if any(x in line.lower() for x in ('out of memory', 'cuda error', 'failed to allocate', 'abort')):
                    failed = True
                    break
            state = {'name': args.name, 'loaded': loaded, 'failed': failed,
                     'returncode': p.poll(), 'seconds_to_marker': time.monotonic() - start,
                     'gpu_before': before, 'gpu_at_marker': gpu_state(),
                     'meminfo': subprocess.check_output(['awk', '/^MemAvailable:|^SwapFree:/{print}', '/proc/meminfo'], text=True).strip(),
                     'log': str(log), 'cmd': cmd}
            (out / 'result.json').write_text(json.dumps(state, indent=2) + '\n')
            print(json.dumps(state, indent=2), flush=True)
        finally:
            if p.poll() is None:
                p.terminate()
                try: p.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    p.kill(); p.wait(timeout=4)
            sel.close(); p.stdout.close()
            (out / 'gpu_after.txt').write_text(gpu_state() + '\n')
    if not loaded:
        print('--- server log tail ---')
        print(''.join(lines[-40:]))
        raise SystemExit(1)


if __name__ == '__main__':
    main()
