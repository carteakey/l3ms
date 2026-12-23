#!/usr/bin/env python3
"""Borrow, drafter and both on NemoChonk v2.1.0, with 512 or 256 MiB of VRAM kept free. combo.py TAG ARM...   Through gpu-slot.sh --router-down.
Arms: live, b (borrow), d (drafter, up to 3 guesses at 0.6), bd (both); add 256 for the smaller margin, e.g. bd256.
Four texts (chat, code, edit, JSON), 320 tokens each, then one long read. Prints peak VRAM, sampled twice a second."""
import os, subprocess, sys, threading, time
from pathlib import Path
R = Path('/home/kchauhan/repos/l3ms'); OUT = Path(__file__).resolve().parent
os.environ.setdefault('DRAFT', '/mnt/media/models/NemoChonk-Nano-DFlash2-tlwu-Q4_0.gguf')
sys.path.insert(0, str(R / 'logs/results/nemochonk-dflash2-20261222/harness'))
tag, arms = sys.argv[1], sys.argv[2:]; sys.argv[1:] = ['load']
import dflash_bench as d
d.OUT = OUT; FIT = 3770          # cache the engine picks for live at 512 MiB spare
DRAFT = 301 + 20 + 90 + 72       # draft weights, its context, rollback state, larger shared scratch (from the 2026-12-22 logs)
OWN = int(os.environ.get('OWN', '190'))  # the draft's own scratch when borrow is on; estimate, replace with the logged value
for a in arms:
    spare = 256 if a.endswith('256') else 512; k = a.removesuffix('256')
    env = {**d.COLDS['cd50t4'], 'LLAMA_CHONK_CPU_COLD_PIN': '0', 'LLAMA_MOE_CACHE_BORROW': '1' if 'b' in k else '0'}
    args = ['-fitt', str(spare)]
    if k in ('d', 'bd'):
        args = d.df(3, .6)[1]; os.environ['MIB'] = str(FIT - DRAFT - (OWN if k == 'bd' else 0) + 512 - spare)
    d.ARMS[a] = (d.U, args, env)
    peak, stop = [0], threading.Event()
    def watch():
        while not stop.wait(.5):
            try: peak[0] = max(peak[0], int(subprocess.check_output(['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'], text=True).split()[0]))
            except (subprocess.CalledProcessError, ValueError, IndexError): pass
    t = threading.Thread(target=watch); t.start()
    try: d.run(a, tag)
    finally: stop.set(); t.join()
    txt = (OUT / f'{a}.{tag}.server.log').read_text(errors='replace')
    print(f'  {a}: peak VRAM {peak[0]} of 12282 MiB, cache', os.environ.get('MIB') if 'd' in k else 'fit', '|', *[l.split(' I ')[-1][:150] for l in txt.splitlines()
          if 'borrow_create' in l or 'not sharing' in l or 'out of memory' in l.lower() or ('sched_reserve' in l and 'CUDA0 compute' in l)], sep='\n    ', flush=True)
