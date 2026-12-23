#!/usr/bin/env python3
"""Can the 816 MiB expert landing area be used better? NemoChonk at the live settings (128K, -ub 2048, CPU/PCIe split).
measure.py probe | borrow TAG ARM...   Arms: b0 (borrow off, as live), b1 (on), both on the v2.1.0 build. Run through gpu-slot.sh --router-down.
probe: start one server that prints the compute buffer size per batch width, with scheduler copies of the experts and without. Timing does not matter.
borrow: the usual speed test. Needs a quiet PC and the same PIN in every arm."""
import os, re, signal, subprocess, sys, time, urllib.request
from pathlib import Path
R = Path('/home/kchauhan/repos/l3ms'); OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(R / 'logs/results/nemochonk-dflash2-20261222/harness'))
mode, rest = sys.argv[1], sys.argv[2:]; sys.argv[1:] = ['load']
import dflash_bench as d
b = d.b; ENV = {**d.COLDS['cd50t4'], 'LLAMA_CHONK_CPU_COLD_PIN': '0'}
PROBE = R / 'vendor/llama.cpp-chonk-dflash2/build/bin-probe'
b.guard, b.OUT = d.guard, OUT
if mode == 'borrow':
    tag, *arms = rest
    for i, a in enumerate(arms, 1):
        b.SERVE[a] = (d.U, [], {**ENV, 'LLAMA_MOE_CACHE_BORROW': a[1]}); b.serve(a, f'{tag}.{i}')
elif mode == 'probe':
    d.guard(); log = OUT / 'probe.server.log'
    cmd = b.SCOPE + [str(PROBE / 'llama-server'), '--load-mode', 'auto', '-m', b.MODEL, '-ngl', '99', '--fit', 'off', '-fa', 'on', '-ctk', 'q8_0', '-ctv', 'q8_0',
        '-c', '131072', '-np', '1', '-b', '4096', '-ub', '2048', '--cache-ram', '0', '--cpu-moe', '-ot', r'token_embd\.weight=CPU', '--moe-cache-fit', '-fitt', '512',
        '--moe-cache-cpu-share', '0.00', '--no-warmup', '-lv', '4', '-t', '10', '-tb', '16', '--host', '127.0.0.1', '--port', str(b.PORT)]
    with log.open('wb') as lf:
        p = subprocess.Popen(cmd, env=b.environ(PROBE, {**ENV, 'LLAMA_CHONK_RESERVE_PROBE': '1'}), stdout=lf, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            for _ in range(240):
                if p.poll() is not None: break
                try:
                    if urllib.request.urlopen(f'http://127.0.0.1:{b.PORT}/health', timeout=2).status == 200: break
                except OSError: time.sleep(.5)
        finally:
            if p.poll() is None:
                os.killpg(p.pid, signal.SIGTERM); p.wait(30)
    print('\n'.join(l for l in log.read_text(errors='replace').splitlines() if re.search(r'reserve probe|compute buffer size', l)) or f'no probe lines, see {log}')
