#!/usr/bin/env python3
"""One 4K-context KLD arm; run reference, floor, then candidate/control separately."""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

if not os.getenv('NC_BENCH_NOSWAP'):
    os.execvp('systemd-run', ['systemd-run', '--user', '--scope', '--quiet',
        '-p', 'MemorySwapMax=0', 'env', 'NC_BENCH_NOSWAP=1', sys.executable, '-Bu',
        sys.argv[0], *sys.argv[1:]])

ROOT = Path('/home/kchauhan/repos/l3ms')
WORK = ROOT / 'logs/results/nemochonk-pin26-20261221/kld'
WORK.mkdir(parents=True, exist_ok=True)
MODEL = Path('/mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf')
CORPUS = ROOT / 'logs/results/qwen4-kld-20261209/corpus.txt'
REF_BIN = ROOT / 'vendor/llama.cpp-master-next/build/bin/llama-perplexity'
BASE = ROOT / '.local/nemochonk-recovery/context-128k-20261221/kld-4096/ref-nemo-f16.kld'
CTX = 4096
CHUNKS = 8
CG = Path('/sys/fs/cgroup') / Path('/proc/self/cgroup').read_text().split('0::')[-1].strip().lstrip('/')
assert (CG / 'memory.swap.max').read_text().strip() == '0'


def avail():
    for line in Path('/proc/meminfo').read_text().splitlines():
        if line.startswith('MemAvailable:'):
            return int(line.split()[1]) // 1024
    return 0


def gpu():
    return subprocess.check_output(['nvidia-smi', '--query-gpu=memory.used',
        '--format=csv,noheader,nounits'], text=True).strip()


def main():
    mode = os.environ.get('NEMO_MODE', 'candidate')
    name = os.environ.get('NEMO_ARM', mode)
    assert mode in ('reference', 'floor', 'control', 'candidate'), mode
    assert mode != 'reference', 'the reused f16 reference base is read-only in this experiment'
    if mode in ('control', 'candidate'):
        binary = Path(os.environ['NEMO_PPL_BIN'])
    else:
        binary = REF_BIN
    assert binary.exists(), binary
    if mode in ('floor', 'control', 'candidate'):
        assert BASE.exists(), f'missing {BASE}; run NEMO_MODE=reference first'
    av0 = avail()
    assert av0 >= 48000, f'MemAvailable {av0} MiB < 48000'
    assert subprocess.run(['pgrep', '-c', '-x', 'ardia'], capture_output=True, text=True).stdout.strip() in ('0', ''), 'ardia is running'
    env = dict(os.environ)
    for key in list(env):
        if key.startswith('LLAMA_'):
            env.pop(key)
    env['LD_LIBRARY_PATH'] = str(binary.parent)
    if mode in ('control', 'candidate'):
        env.update({
            'LLAMA_NEMOCHONK_GDP3': 'compact', 'LLAMA_NEMOCHONK_MOE_PREFETCH': '1',
            'LLAMA_CHONK_MOE_PREFETCH': '1', 'LLAMA_CHONK_GRAPH_CACHE': '1',
            'LLAMA_MOE_CACHE_FILL_CTAS': '4', 'LLAMA_MOE_CACHE_MAX_IN_GRAPH': '8',
            'LLAMA_MOE_CACHE_BORROW': '1', 'LLAMA_MOE_PREFILL_STREAM': '1',
            'LLAMA_MOE_PREFILL_STREAM_SELECTIVE': '1', 'LLAMA_MOE_PREFILL_STREAM_LOOKAHEAD': '1',
            'LLAMA_MOE_CACHE_WARMUP': '1', 'LLAMA_MOE_CACHE_DIRECT_IO': '0',
            'LLAMA_MOE_CACHE_STATS': '1',
        })
        # Keep the serving pin policy explicit. The outer LLAMA_* environment is
        # stripped above so an unrelated shell cannot silently change the arm.
        if os.environ.get('NEMO_PIN_RESERVE_MIB'):
            env['LLAMA_MOE_PIN_RESERVE_MIB'] = os.environ['NEMO_PIN_RESERVE_MIB']
        if os.environ.get('NEMO_PIN_LAYERS'):
            env['LLAMA_MOE_PIN_LAYERS'] = os.environ['NEMO_PIN_LAYERS']
        if os.environ.get('NEMO_CACHE_DIRECT_IO'):
            env['LLAMA_MOE_CACHE_DIRECT_IO'] = os.environ['NEMO_CACHE_DIRECT_IO']
    if mode in ('reference', 'floor'):
        cmd = [str(binary), '-m', str(MODEL), '-f', str(CORPUS),
               '-c', str(CTX), '-b', str(CTX), '-ub', '512', '--chunks', str(CHUNKS),
               '-ngl', '99', '--cpu-moe', '-fa', 'on', '--threads', '10',
               '--kl-divergence-base', str(BASE)]
        if mode == 'floor':
            cmd.append('--kl-divergence')
    else:
        cmd = [str(binary), '-m', str(MODEL), '-ngl', '99', '--fit', 'off', '-fa', 'on',
               '-ctk', 'q8_0', '-ctv', 'q8_0', '--cpu-moe', '-ot', r'token_embd\.weight=CPU',
               '--moe-cache-mib', '4608', '--moe-cache-cpu-share', '0.00',
               '-c', str(CTX), '-b', str(CTX), '-ub', '512', '-t', '10', '-tb', '16',
               '--kl-divergence', '--kl-divergence-base', str(BASE), '--chunks', str(CHUNKS),
               '--load-mode', os.environ.get('NEMO_LOAD_MODE', 'auto')]
        # NEMO_MODE=control uses the unpatched live MegaChonk binary; candidate
        # uses the isolated PR #35176 binary. Both receive identical arguments.
    assert not (WORK / f'{name}.result.json').exists(), f'refusing to overwrite {name}'
    log = WORK / f'{name}.log'
    (WORK / f'{name}.cmd.json').write_text(json.dumps(cmd, indent=2) + '\n')
    receipt_env = {k: v for k, v in env.items() if k == 'LD_LIBRARY_PATH' or k.startswith(('LLAMA_', 'NEMOCHONK_'))}
    (WORK / f'{name}.env.json').write_text(json.dumps(receipt_env, indent=2, sort_keys=True) + '\n')
    (WORK / f'{name}.binary.sha256').write_text(subprocess.check_output(['sha256sum', str(binary)], text=True))
    provenance = WORK / 'reference-base.provenance.json'
    if not provenance.exists():
        provenance.write_text(json.dumps({
            'base': str(BASE), 'base_sha256': subprocess.check_output(['sha256sum', str(BASE)], text=True).strip(),
            'metadata': str(BASE) + '.meta', 'reference_binary': str(REF_BIN),
            'reference_binary_sha256': subprocess.check_output(['sha256sum', str(REF_BIN)], text=True).strip(),
        }, indent=2) + '\n')
    print(f'=== {mode} {name} avail={av0} MiB gpu={gpu()} ===', flush=True)
    print(' '.join(cmd), flush=True)
    t0 = time.monotonic()
    with log.open('w') as lf:
        try:
            proc = subprocess.run(cmd, cwd=ROOT, env=env, stdout=lf, stderr=subprocess.STDOUT,
                                  timeout=int(os.environ.get('NEMO_TIMEOUT', '1800')))
            rc = proc.returncode
        except subprocess.TimeoutExpired:
            rc = 124
    elapsed = round(time.monotonic() - t0, 1)
    text = log.read_text(errors='replace')
    metrics = [line for line in text.splitlines() if any(key in line for key in (
        'Mean PPL', 'Mean    KLD', 'Maximum KLD', 'Median  KLD', 'Same top p',
        'Final estimate', 'calculating perplexity', 'saving all logits'))]
    result = {'mode': mode, 'name': name, 'binary': str(binary), 'base': str(BASE),
              'ctx': CTX, 'chunks': CHUNKS, 'ubatch': 512, 'returncode': rc,
              'seconds': elapsed, 'avail_start_mib': av0, 'avail_end_mib': avail(),
              'gpu_end': gpu(), 'swap_peak': (CG / 'memory.swap.peak').read_text().strip()
                  if (CG / 'memory.swap.peak').exists() else 'n/a',
              'metrics': metrics, 'log': str(log)}
    (WORK / f'{name}.result.json').write_text(json.dumps(result, indent=2) + '\n')
    print('\n'.join(metrics), flush=True)
    print('RESULT ' + json.dumps(result), flush=True)
    if mode == 'reference' and rc == 0:
        meta = (f'chunks={CHUNKS} n_ctx={CTX} ubatch=512 model={MODEL} bytes={MODEL.stat().st_size} '
                f'corpus={CORPUS} sha256_16={subprocess.check_output(["sha256sum", str(CORPUS)], text=True).split()[0][:16]} '
                f'reference_bin={REF_BIN}')
        (WORK / 'ref-nemo-f16.kld.meta').write_text(meta + '\n')
    raise SystemExit(rc)


if __name__ == '__main__':
    main()
