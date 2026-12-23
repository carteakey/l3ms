#!/usr/bin/env python3
"""Long-context recall with and without the CPU/PCIe split: recall.py ARM... (run through gpu-slot.sh --router-down).
Eight codes spread over the text; the model must list all of them, so many tokens are written at full depth."""
import json, os, random, signal, subprocess, sys, time, urllib.request
arms = sys.argv[1:]; sys.argv[1:] = ['load']  # import the bench without running arms
import dflash_bench as d
b = d.b; OUT = d.OUT / 'recall'; OUT.mkdir(exist_ok=True)
CORPUS = (d.R / 'logs/results/qwen4-kld-20261209/corpus.txt').read_text()
CITIES = ['Lisbon', 'Osaka', 'Quito', 'Tallinn', 'Nairobi', 'Perth', 'Calgary', 'Bergen']

def post(path, body, t=900):
    r = urllib.request.Request(f'http://127.0.0.1:{b.PORT}{path}', json.dumps(body).encode(), {'Content-Type': 'application/json'})
    return json.load(urllib.request.urlopen(r, timeout=t))

def text(tokens, seed):
    n = len(post('/tokenize', {'content': CORPUS[:200000]})['tokens']); ratio = min(len(CORPUS), 200000) / n
    body = (CORPUS + '\n') * 200; body = body[:int(tokens * ratio)]
    rng = random.Random(seed); codes = {c: f'{rng.choice("BDFGKLMR")}{rng.randint(10000, 99999)}' for c in CITIES}
    parts, step = [], len(body) // 8
    for i, c in enumerate(CITIES):
        parts += [body[i * step:(i + 1) * step - step // 9], f'\n\nNote: the vault code for {c} is {codes[c]}.\n\n', body[(i + 1) * step - step // 9:(i + 1) * step]]
    return ''.join(parts), codes

for arm in arms:
    d.guard(); bindir, args, extra = d.ARMS[arm]; TAG = os.environ.get('RTAG', ''); row = {'arm': arm + TAG, 'pin': os.environ['V21_PIN_LAYERS']}
    cmd = b.SCOPE + [str(bindir / 'llama-server'), '--load-mode', 'auto', '-m', b.MODEL, '-ngl', '99', '--fit', 'off', '-fa', 'on',
        '-ctk', 'q8_0', '-ctv', 'q8_0', '-c', '131072', '-np', '1', '-b', '4096', '-ub', '2048', '--cache-ram', '0', '--cpu-moe',
        '-ot', r'token_embd\.weight=CPU', '--moe-cache-fit', '-fitt', '512', '--moe-cache-cpu-share', '0.00', '--reasoning-effort', 'low',
        '--no-warmup', '-lv', '4', '-t', '10', '-tb', '16', '--jinja', '--chat-template-file', b.TEMPLATE, '--host', '127.0.0.1',
        '--port', str(b.PORT), '--no-chat-input-special'] + args
    with (OUT / f'{arm}{TAG}.server.log').open('wb') as lf:
        p = subprocess.Popen(cmd, env=b.environ(bindir, {**extra, 'LLAMA_NEMOCHONK_PARSER': '1'}), stdout=lf, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            t0 = time.monotonic()
            while True:
                assert p.poll() is None and time.monotonic() - t0 < 180, 'server did not start'
                try:
                    if urllib.request.urlopen(f'http://127.0.0.1:{b.PORT}/health', timeout=2).status == 200: break
                except OSError: time.sleep(.5)
            for size, seed in [x for x in ((20000, 1), (122000, 2)) if str(x[0]) in os.environ.get('SIZES', '20000,122000')]:
                t, codes = text(size, seed)
                r = b.chat([{'role': 'user', 'content': t + '\n\nThe text above contains notes with vault codes. List every city and its vault code, '
                            'one per line, then write two paragraphs summarising what the rest of the text is about.'}], int(os.environ.get('NMAX', '700')), 7)
                found = {c: codes[c] in r['text'].split('|', 1)[1] for c in codes}; thought = sum(codes[c] in r['text'].split('|', 1)[0] for c in codes)
                row[str(size)] = {'prompt': r['pn'], 'read': r['pp'], 'write': r['tg'], 'n': r['n'], 'found': sum(found.values()), 'in_reasoning': thought, 'missed': [c for c in found if not found[c]]}
                (OUT / f'{arm}{TAG}.{size}.txt').write_text(json.dumps(codes) + '\n' + r['text'])
            row.update(vram=b.vram(), avail=b.avail())
        except Exception as e: row['error'] = repr(e)
        finally:
            if p.poll() is None:
                os.killpg(p.pid, signal.SIGTERM)
                try: p.wait(20)
                except subprocess.TimeoutExpired: os.killpg(p.pid, signal.SIGKILL); p.wait(20)
    time.sleep(3); print(json.dumps(row), flush=True)
    with (OUT / 'runs.jsonl').open('a') as f: f.write(json.dumps(row) + '\n')
