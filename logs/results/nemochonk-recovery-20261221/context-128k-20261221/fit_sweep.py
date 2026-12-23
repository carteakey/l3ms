#!/usr/bin/env python3
"""Stop each server immediately after its no-alloc fit breakdown.

The huge fit target forces the fit path to report projected memory and then fail;
we terminate on the projection line before the fallback real model load starts.
"""
import argparse
import os
import re
import selectors
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path('<L3MS_ROOT>')
WORK = ROOT / '.local/nemochonk-recovery/context-128k-20261221'
MODEL = '<MEDIA_ROOT>/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf'
TEMPLATE = ROOT / 'vendor/llama.cpp-chonk/models/templates/mistralai-NemoChonk.jinja'

ENV = os.environ.copy()
ENV.update({
    'LLAMA_NEMOCHONK_GDP3': 'compact',
    'LLAMA_NEMOCHONK_MOE_PREFETCH': '1',
    'LLAMA_CHONK_MOE_PREFETCH': '1',
    'LLAMA_CHONK_GRAPH_CACHE': '1',
    'LLAMA_MOE_CACHE_FILL_CTAS': '4',
    'LLAMA_MOE_CACHE_MAX_IN_GRAPH': '8',
    'LLAMA_MOE_CACHE_BORROW': '1',
    'LLAMA_MOE_PREFILL_STREAM': '1',
    'LLAMA_MOE_PREFILL_STREAM_SELECTIVE': '1',
    'LLAMA_MOE_PREFILL_STREAM_LOOKAHEAD': '1',
    'LLAMA_MOE_CACHE_WARMUP': '1',
    'LLAMA_MOE_CACHE_DIRECT_IO': '0',
    'LLAMA_MOE_CACHE_STATS': '1',
})


def probe(binary: Path, ctx: int, batch: int, ubatch: int, moe_mib: int, log: Path, port: int):
    cmd = [
        str(binary), '-m', MODEL, '--alias', 'fit-probe',
        '-ngl', '99', '--fit', 'on', '--fit-target', '999999', '--fit-ctx', '131072',
        '-fa', 'on', '-ctk', 'q8_0', '-ctv', 'q8_0',
        '-c', str(ctx), '-np', '1', '-b', str(batch), '-ub', str(ubatch),
        '--cpu-moe', '-ot', r'token_embd\.weight=CPU',
        '--moe-cache-mib', str(moe_mib), '--moe-cache-cpu-share', '0.00',
        '--reasoning-effort', 'low', '--no-warmup', '-lv', '4',
        '-t', '10', '-tb', '16', '--jinja', '--chat-template-file', str(TEMPLATE),
        '--host', '127.0.0.1', '--port', str(port), '--load-mode', 'none',
    ]
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open('w') as fh:
        p = subprocess.Popen(cmd, cwd=ROOT, env=ENV, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, bufsize=1)
        sel = selectors.DefaultSelector()
        sel.register(p.stdout, selectors.EVENT_READ)
        deadline = time.monotonic() + 45
        stopped = False
        lines = []
        try:
            while time.monotonic() < deadline:
                if p.poll() is not None:
                    break
                events = sel.select(timeout=0.25)
                if not events:
                    continue
                line = p.stdout.readline()
                if not line:
                    continue
                fh.write(line)
                fh.flush()
                lines.append(line)
                if 'projected to use' in line or 'failed to fit params' in line:
                    # The breakdown and projection have already been emitted. Do not
                    # allow the fallback real allocation to proceed.
                    p.terminate()
                    stopped = True
                    break
            if not stopped and p.poll() is None:
                p.terminate()
            try:
                p.wait(timeout=4)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait(timeout=4)
            # Drain anything already buffered without blocking.
            while True:
                line = p.stdout.readline()
                if not line:
                    break
                fh.write(line)
                lines.append(line)
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()
            sel.close()
            p.stdout.close()
    text = ''.join(lines)
    rows = [ln.strip() for ln in lines if any(k in ln for k in (
        'memory breakdown', '  - CUDA0', '  - Host', 'projected to use',
        'failed to fit params', 'context size set by user'))]
    return {'cmd': cmd, 'returncode': p.returncode, 'stopped_at_projection': stopped,
            'rows': rows, 'log': str(log), 'text': text}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--binary', type=Path, required=True)
    ap.add_argument('--out', type=Path, default=WORK / 'fit-sweep')
    ap.add_argument('--ctx', type=int, default=131072)
    ap.add_argument('--batch', type=int, default=4096)
    ap.add_argument('--ubatches', default='4096,2048,1024,512,256,128')
    ap.add_argument('--moe-mib', type=int, default=4608)
    ap.add_argument('--port', type=int, default=18200)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    results = []
    for i, ub in enumerate(int(x) for x in args.ubatches.split(',')):
        log = args.out / f'ctx{args.ctx}_b{args.batch}_ub{ub}_moe{args.moe_mib}.log'
        print(f'=== ubatch {ub} ===', flush=True)
        r = probe(args.binary, args.ctx, args.batch, ub, args.moe_mib, log, args.port + i)
        results.append(r)
        for row in r['rows']:
            print(row, flush=True)
        print(f"rc={r['returncode']} stopped={r['stopped_at_projection']} log={log}", flush=True)
    (args.out / 'summary.txt').write_text('\n\n'.join(
        f"=== {Path(r['log']).name} ===\n" + '\n'.join(r['rows']) for r in results) + '\n')


if __name__ == '__main__':
    main()
