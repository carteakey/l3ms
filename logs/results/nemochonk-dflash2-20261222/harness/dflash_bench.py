#!/usr/bin/env python3
"""DFlash 2 on NemoChonk: dflash_bench.py TAG ARM...   Run through maintenance/gpu-slot.sh --router-down.
Same launch settings as serving (streaming prefill on, borrow off), 26 pinned layers in every arm, greedy."""
import importlib.util, json, os, re, signal, subprocess, sys, time, urllib.request
from pathlib import Path
os.environ.update(V21_OVERLAP='1', V21_PIN_LAYERS=os.environ.get('PIN', '26'))
R = Path('/home/kchauhan/repos/l3ms')
spec = importlib.util.spec_from_file_location('b', R / 'logs/results/megachonk-v21-20261221/harness/bench.py')
b = importlib.util.module_from_spec(spec); spec.loader.exec_module(b)
NEW = R / 'vendor/llama.cpp-chonk-dflash2/build/bin'
OUT = R / 'logs/results/nemochonk-dflash2-20261222'
D = os.environ.get('DRAFT', '/mnt/media/models/NemoChonk-Nano-DFlash2-tlwu-Q8_0.gguf')

def df(n, pmin=0.0, fitt=1024, batch=2048, env=None):
    return (NEW, ['-md', D, '-ngld', '99', '--spec-type', 'draft-dflash2', '--spec-draft-n-max', str(n), '--spec-draft-p-min', str(pmin),
                  '-b', str(batch), '-fitt', str(fitt)], env or {})
ARMS = {'live': (b.OLD, [], {}), 'new': (NEW, [], {}),
        **{f'd{n}': df(n) for n in (1, 2, 3, 5, 7)},
        **{f'd{n}p{int(p*100)}': df(n, p) for n in (3, 5, 7) for p in (.4, .5, .6, .7)}}
# CPU computes some missed experts from RAM instead of copying them over PCIe (approximate: CPU Q8_0 activations)
COLD = {'LLAMA_CHONK_CPU_COLD_MISS': '1', 'LLAMA_CHONK_CPU_COLD_ALLOW_APPROX': '1', 'LLAMA_MOE_CACHE_BORROW': '0'}
def cold(per_layer, rows=1, crf='1.25', **kw): return {**COLD, 'LLAMA_CHONK_CPU_COLD_MAX_PER_LAYER': str(per_layer),
    'LLAMA_CHONK_CPU_COLD_MAX_ROWS': str(rows), 'LLAMA_CHONK_CPU_COLD_MAX_CRF': crf, **kw}
COLDS = {'c4': cold(4), 'c2': cold(2), 'c10': cold(10, crf='1000'), 'c10t6': cold(10, crf='1000', LLAMA_CHONK_CPU_COLD_THREADS='6'),
         'cd35': cold(10, crf='1000', CHONK_DUAL_PIPE_CPU_FRAC='0.35'), 'cd50': cold(10, crf='1000', CHONK_DUAL_PIPE_CPU_FRAC='0.5'), 'cd50t6': cold(10, crf='1000', CHONK_DUAL_PIPE_CPU_FRAC='0.5', LLAMA_CHONK_CPU_COLD_THREADS='6'), 'cd50t4': cold(10, crf='1000', CHONK_DUAL_PIPE_CPU_FRAC='0.5', LLAMA_CHONK_CPU_COLD_THREADS='4'),
         'cd68': cold(10, crf='1000', CHONK_DUAL_PIPE_CPU_FRAC='0.68')}
ARMS.update({k: (NEW, [], v) for k, v in COLDS.items()})
ARMS.update({f'{d}+{k}': (ARMS[d][0], ARMS[d][1], v) for d in list(ARMS) if d[0] == 'd' for k, v in COLDS.items()})
# Engine comparison: live build (l*) against the v2.1 candidate (u*), both with the 50/50 split
U = R / 'vendor/llama.cpp-chonk-v21/build/bin'
SWEEP = {k: '1' for k in ('CHONK_PP_SINGLE_SWEEP', 'CHONK_PP_SINGLE_SWEEP_GROUPED', 'LLAMA_CHONK_BATCHED_PREFILL', 'CHONK_GDP3_MMA', 'CHONK_GDP3_V2',
         'CHONK_GDP3_FUSE_CONV_COPY', 'CHONK_GDP3_FUSE_NORM', 'CHONK_SWEEP_FUSE_HC', 'CHONK_GDP3_STREAM_OVERLAP', 'CHONK_INDEXER_TC',
         'CHONK_PP_SPARSE_FA_ALL_TILES', 'CHONK_PP_SPARSE_FA_GQA16', 'CHONK_PP_DIRECT_TOPK_FA', 'CHONK_DSA_RADIX_TOPK_2PASS')}
SWEEP.update(CHONK_PP_SPARSE_FA_NCOLS1='4', CHONK_GDP3_MMA_MODE='exact')
ARMS.update(lcd50=(b.OLD, [], COLDS['cd50t4']), ucd50=(U, [], COLDS['cd50t4']), u=(U, [], {}), fix=(NEW, [], COLDS['cd50t4']), fixfree=(NEW, [], {**COLDS['cd50t4'], 'LLAMA_CHONK_CPU_COLD_PIN': '0'}), ucd50s=(U, [], {**COLDS['cd50t4'], **SWEEP}))
CODE = '''def load(path):
    f = open(path)
    rows = []
    for line in f.readlines():
        parts = line.strip().split(",")
        rows.append({"id": int(parts[0]), "name": parts[1], "price": float(parts[2])})
    return rows

def total(rows):
    t = 0
    for r in rows:
        t = t + r["price"]
    return t

def cheapest(rows):
    best = rows[0]
    for r in rows:
        if r["price"] < best["price"]:
            best = r
    return best
'''
PROMPTS = {
 'chat': 'Explain to a curious adult why the sky is blue but sunsets are red. Write about four paragraphs.',
 'code': 'Write a Python class for an LRU cache with get, put, delete and resize, type hints and docstrings, then a few unit tests.',
 'edit': 'Return the full file with type hints added and the file closed properly. Change nothing else.\n\n```python\n' + CODE + '```',
 'json': 'Return only a JSON array with one object per planet of the solar system, with keys name, order, type, moons, radius_km, has_rings.',
}

def guard():
    # RAM for the pinned layers (1,632 MiB each) + the engine's 6,144 MiB reserve + 1,500 for the rest of the process.
    # Waits a little, because the job before us may still be giving memory back.
    need = int(os.environ['V21_PIN_LAYERS']) * 1632 + 6144 + 1500
    for _ in range(60):
        if b.avail() >= need and b.vram() < 600: break
        time.sleep(1)
    assert b.avail() >= need, f'only {b.avail()} MiB available, need {need}'
    assert b.vram() < 600, f'{b.vram()} MiB VRAM already in use'
    s = subprocess.run(['systemctl', '--user', 'is-active', 'llama-swap.service'], capture_output=True, text=True).stdout.strip()
    assert s != 'active', 'llama-swap is active'

def cpu_s(pid):  # CPU seconds used by the whole process
    f = Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split(); return (int(f[11]) + int(f[12])) / os.sysconf('SC_CLK_TCK')

def run(arm, tag):
    guard(); bindir, args, extra = ARMS[arm]
    log = OUT / f'{arm}.{tag}.server.log'
    cmd = b.SCOPE + [str(bindir / 'llama-server'), '--load-mode', 'auto', '-m', b.MODEL, '-ngl', '99', '--fit', 'off', '-fa', 'on',
        '-ctk', 'q8_0', '-ctv', 'q8_0', '-c', '131072', '-np', '1', '-b', '4096', '-ub', '2048', '--cache-ram', '0', '--cpu-moe',
        '-ot', r'token_embd\.weight=CPU', '--moe-cache-fit', '-fitt', '512', '--moe-cache-cpu-share', '0.00', '--reasoning-effort', 'low',
        '--no-warmup', '-lv', '4', '-t', '10', '-tb', '16', '--jinja', '--chat-template-file', b.TEMPLATE, '--host', '127.0.0.1',
        '--port', str(b.PORT), '--no-chat-input-special'] + args
    if '-md' in args:  # --moe-cache-fit cannot measure a DFlash draft yet and silently leaves the cache off
        cmd.remove('--moe-cache-fit'); cmd += ['--moe-cache-mib', os.environ.get('MIB', '2700')]
    row = {'arm': arm, 'tag': tag, 'args': args, 'env': extra, 'mib': os.environ.get('MIB', '2700') if '-md' in args else 'fit', 'draft': D if '-md' in args else None, 'avail_start': b.avail(), 'ok': False}
    t0 = time.monotonic(); texts = {}
    with log.open('wb') as lf:
        p = subprocess.Popen(cmd, env=b.environ(bindir, {**extra, 'LLAMA_NEMOCHONK_PARSER': '1'}), stdout=lf, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            while True:
                assert p.poll() is None, f'server exited rc={p.returncode}'
                assert time.monotonic() - t0 < 180, 'startup timeout'
                try:
                    if urllib.request.urlopen(f'http://127.0.0.1:{b.PORT}/health', timeout=2).status == 200: break
                except OSError: time.sleep(.5)
            row['startup_s'] = round(time.monotonic() - t0, 1)
            ask = lambda t, n: b.chat([{'role': 'user', 'content': t}], n, 7)
            ask(PROMPTS['chat'], 128); ask(PROMPTS['code'], 128)  # warmup
            sp = int(subprocess.check_output(['pgrep', '-f', str(bindir / 'llama-server')], text=True).split()[-1])
            c0, w0 = cpu_s(sp), time.monotonic()
            where = {}
            for k, t in PROMPTS.items():
                time.sleep(float(os.environ.get('PAUSE', '0')))  # let idle workers fall asleep, as in normal use
                r = ask(t, 320)
                where[k] = [Path(f'/proc/{sp}/task/{sp}/stat').read_text().rsplit(')', 1)[1].split()[36]]  # CPU the main thread last ran on; texts[k] = r.pop('text')
                rounds = r['n'] - r['accepted']
                row[k] = {**r, 'per_round': round(r['n'] / rounds, 2)}
            row['main_cpu'] = where; row['cores_writing'] = round((cpu_s(sp) - c0) / (time.monotonic() - w0), 1)
            time.sleep(3); c0 = cpu_s(sp); time.sleep(5); row['cores_idle'] = round((cpu_s(sp) - c0) / 5, 2)
            long = ask(CODE * 75 + '\nReply with exactly OK.', 8)
            row['read'] = [long['pn'], long['pp']]
            row.update(ok=True, vram=b.vram(), mean=round(sum(row[k]['tg'] for k in PROMPTS) / len(PROMPTS), 2))
        except Exception as e: row['error'] = repr(e)
        finally:
            if p.poll() is None:
                os.killpg(p.pid, signal.SIGTERM)
                try: p.wait(20)
                except subprocess.TimeoutExpired: os.killpg(p.pid, signal.SIGKILL); p.wait(20)
    time.sleep(2); txt = log.read_text(errors='replace')
    g = lambda rx: (re.findall(rx, txt) or [None])[-1]
    row.update(slots=g(r'warmup: populated \d+/(\d+) MoE'), pinned=g(r'allocated (\d+/\d+) requested'),
               draft_stats=g(r'statistics\s+draft-dflash2: (.*)'), cpu_misses=g(r'ubatch <= 8: .*?\((\d+) on the CPU'),
               hit=g(r'ubatch <= 8: .*?hit rate = ([\d.]+)%'), fallback=g(r'"prefill_fallback_count":([\d.]+)'))
    (OUT / f'{arm}.{tag}.texts.json').write_text(json.dumps(texts, indent=1))
    with (OUT / 'runs.jsonl').open('a') as f: f.write(json.dumps(row) + '\n')
    print(arm, 'mean', row.get('mean'), {k: (row[k]['tg'], row[k]['per_round']) for k in PROMPTS if k in row}, 'read', row.get('read'),
          'slots', row['slots'], 'hit', row['hit'], 'pin', row['pinned'], 'fb', row['fallback'], 'cpu', row['cpu_misses'], 'cores', row.get('cores_writing'), 'idle', row.get('cores_idle'), row.get('error', ''), flush=True)

if sys.argv[1] == 'kld':  # one token per ubatch, so scoring takes the same path as writing (large batches never use the CPU split)
    b.guard, b.OUT = guard, OUT
    TAG = os.environ.get("KTAG", "")
    for a in sys.argv[2:]:
        env = ARMS[a][2] or {'LLAMA_MOE_CACHE_BORROW': '0'}
        b.NEW = ARMS[a][0]
        class ShortName(type(OUT)):  # the engine settings in the log name can pass the 255-byte limit
            def __truediv__(self, x): return OUT / (f'kld-{a}{TAG}.log' if str(x).startswith('kld-') else x)
        b.OUT = ShortName(OUT)
        b.kld('new:' + os.environ.get('KSPEC', '1k:1') + ':' + ','.join(f'{k}={v}' for k, v in env.items()), a + TAG)
elif sys.argv[1] == 'steady':  # the earlier 384-token prompts, comparable with the 41-42 t/s results: steady TAG ARM...
    b.guard, b.OUT = guard, OUT / 'steady'
    for i, a in enumerate(sys.argv[3:], 1):
        b.SERVE[a] = ARMS[a]; b.serve(a, f'{sys.argv[2]}.{i}')
else:
    for a in sys.argv[2:]: run(a, sys.argv[1])
