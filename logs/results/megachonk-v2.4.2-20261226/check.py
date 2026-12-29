#!/usr/bin/env python3
"""MegaChonk on chonk.cpp v2.1.0 against live, both with the live launcher's CPU/PCIe split settings.
check.py speed TAG ARM... | kld SPEC ARM... (SPEC 1k:1 or 4k:2048) | recall TAG ARM... (eight codes at 20K and 122K). Arms: live, v210. Run through gpu-slot.sh --router-down.
Only `speed` needs a quiet machine."""
import os, sys
from pathlib import Path
R = Path('/home/kchauhan/repos/l3ms'); OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(R / 'logs/results/nemochonk-dflash2-20261222/harness'))
mode, tag, arms = sys.argv[1], sys.argv[2], sys.argv[3:]; sys.argv[1:] = ['load']  # import the bench without running arms
import dflash_bench as d
b = d.b; ENV = {**d.COLDS['cd50t4'], 'LLAMA_CHONK_CPU_COLD_PIN': '0'}
V242 = str(R / 'vendor/llama.cpp-chonk-v242/build/bin'); NEWENV = {**ENV, 'CHONK_PIN_BUDGET_GIB': '64', 'CHONK_MM_SMALL_K': '1'}
ARMS = {'live': (d.U, [], ENV), 'v242': (type(d.U)(V242) if not isinstance(d.U, str) else V242, [], NEWENV)}
b.OUT = OUT  # d.guard now calls b.guard, so replacing b.guard with it loops forever
if mode == 'speed':
    for i, a in enumerate(arms, 1):
        b.SERVE[a] = ARMS[a]; b.serve(a, f'{tag}.{i}')
elif mode == 'kld':
    for a in arms:
        b.NEW = ARMS[a][0]; name = f"kld-{a}-{tag.replace(':', '-')}.log"
        class ShortName(type(OUT)):  # the settings in the default log name pass the 255-byte limit
            def __truediv__(self, x): return OUT / (name if str(x).startswith('kld-') else x)
        b.OUT = ShortName(OUT)
        b.kld(f'new:{tag}:' + ','.join(f'{k}={v}' for k, v in ARMS[a][2].items()), a)
elif mode == 'recall':
    import runpy
    d.ARMS.update(ARMS); d.OUT = OUT; sys.argv[1:] = arms; os.environ['RTAG'] = '-' + tag; os.environ.setdefault('NMAX', '2000')
    runpy.run_path(str(R / 'logs/results/nemochonk-dflash2-20261222/harness/recall.py'), run_name='__main__')
