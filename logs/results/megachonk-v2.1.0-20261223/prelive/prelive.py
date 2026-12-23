#!/usr/bin/env python3
"""Image, tool and long-chat tests before a switch: prelive.py tools|vision|long ARM...   (arms: v210, live). Run through gpu-slot.sh --router-down.
Starts the real launcher with the real llama-swap.yaml flags; only the engine folder, host and port differ. v210 = vendor/llama.cpp-chonk-v21."""
import base64, io, json, os, re, shlex, signal, subprocess, sys, time, urllib.request
from pathlib import Path
import yaml
from PIL import Image, ImageDraw
sys.dont_write_bytecode = True
R = Path('/home/kchauhan/repos/l3ms'); OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(R / 'logs/results/megachonk-v21-20261221/harness'))
import p0_http2 as h
b, U = h.b, h.U
TREE = {'v210': R / 'vendor/llama.cpp-chonk-v21', 'live': R / 'vendor/llama.cpp-chonk'}
PINS = {'tools': '24', 'long': '24', 'vision': '20'}

def start(mode, arm):
    b.guard()
    root = Path(os.environ['TMPROOT']) / arm; (root / 'vendor').mkdir(parents=True, exist_ok=True)
    link = root / 'vendor/llama.cpp-chonk'
    if not link.is_symlink(): link.symlink_to(TREE[arm])
    prof = 'nemochonk-95b-a7b-vision' if mode == 'vision' else 'nemochonk-95b-a7b'
    cmd = yaml.safe_load((R / 'llama-swap.yaml').read_text())['models'][prof]['cmd']
    cmd = shlex.split(cmd.replace('${env.L3MS_ROOT}', str(R)).replace('${inference_port}', str(b.PORT)).replace('0.0.0.0', '127.0.0.1').replace('token_embd\\.', 'token_embd\\\\.'))
    env = {k: v for k, v in os.environ.items() if not k.startswith(('LLAMA_', 'CHONK_', 'GGML_', 'NEMOCHONK_', 'LD_LIB'))}
    env.update(L3MS_ROOT=str(root), NEMOCHONK_ENGINE='vendor/llama.cpp-chonk', NEMOCHONK_FORCE_PIN_LAYERS=PINS[mode])
    log = OUT / f'{mode}.{arm}.server.log'
    with log.open('wb') as lf:
        p = subprocess.Popen(b.SCOPE + cmd, env=env, stdout=lf, stderr=subprocess.STDOUT, start_new_session=True)
    t0 = time.monotonic()
    while True:
        if p.poll() is not None or time.monotonic() - t0 > 300: stop(p); raise SystemExit(f'{arm} did not start, see {log}')
        try:
            if urllib.request.urlopen(f'http://127.0.0.1:{b.PORT}/health', timeout=2).status == 200: return p, log
        except OSError: time.sleep(.5)

def stop(p):
    if p.poll() is None:
        os.killpg(p.pid, signal.SIGTERM)
        try: p.wait(30)
        except subprocess.TimeoutExpired: os.killpg(p.pid, signal.SIGKILL); p.wait(30)
    time.sleep(3)

def ask(msgs, n=768, **kw):
    body = {'messages': msgs, 'temperature': 0, 'seed': 1, 'max_tokens': n, 'cache_prompt': True, **kw}
    r = urllib.request.Request(h.URL, json.dumps(body).encode(), {'Content-Type': 'application/json'})
    j = json.load(urllib.request.urlopen(r, timeout=600)); t = j['timings']
    return j['choices'][0]['message'], {'read': t['prompt_n'], 'cached': t.get('cache_n'), 'read_ms': round(t['prompt_ms']), 'n': t['predicted_n'], 'tg': round(t['predicted_per_second'], 1), 'finish': j['choices'][0]['finish_reason']}

def run_cases(tag, cases):
    out = {}
    for name, body, stream, check in cases:
        try: code, m = h.post(body, bool(stream)); ok = code == 200 and bool(check(m))
        except Exception as e: code, m, ok = -1, {'exception': repr(e), 'last': locals().get('m')}, False
        out[name] = {'ok': ok, 'code': code, 'reply': m}; print(tag, name, 'PASS' if ok else 'FAIL', code, flush=True)
    return out

def text(k): return b.sweep_prompts()['PP16K_TEXT'][:k * 4]  # about k tokens
SYS = lambda k: [{'role': 'system', 'content': 'Reference text:\n' + text(k) + '\nAnswer briefly.'}]

def tools(arm):
    out = run_cases(arm, h.CASES)
    # the marker with tools: same long system prompt, a different question each time
    for i, city in enumerate(('Paris', 'Tokyo', 'Oslo')):
        m, t = ask(SYS(3000) + U(f'What is the weather in {city}? Use the tool.'), tools=[h.WX])
        c = h.calls(m); ok = len(c) == 1 and city.lower() in c[0][1]['city'].lower() and h.clean(m)
        out[f'long_system_{city}'] = {'ok': ok, 'reply': m, **t}; print(arm, f'long_system_{city}', 'PASS' if ok else 'FAIL', t, flush=True)
    return out

def picture(num, left, right):
    im = Image.new('RGB', (768, 512), 'white'); d = ImageDraw.Draw(im)
    d.ellipse((60, 160, 260, 360), fill=left); d.rectangle((500, 160, 700, 360), fill=right); d.text((310, 40), num, fill='black', font_size=72)
    f = io.BytesIO(); im.save(f, 'PNG'); return {'type': 'image_url', 'image_url': {'url': 'data:image/png;base64,' + base64.b64encode(f.getvalue()).decode()}}

def vision(arm):
    out = run_cases(arm, h.vision_cases())
    A, B = picture('4827', 'red', 'blue'), picture('9316', 'green', 'orange')
    T = lambda t: {'type': 'text', 'text': t}
    q = 'What number is written, what colour is the circle, and what colour is the square? Answer in one line.'
    def rec(name, msgs, words, **kw):
        try:
            m, t = ask(msgs, **kw); s = (m.get('content') or '').lower(); ok = all(w in s for w in words) and h.clean(m)
        except Exception as e: m, t, ok = {'exception': repr(e)}, {}, False
        out[name] = {'ok': ok, 'reply': m, **t}; print(arm, name, 'PASS' if ok else 'FAIL', t, repr(m.get('content') or m)[:160], flush=True); return m
    a = [{'role': 'user', 'content': [A, T(q)]}]
    m = rec('read_a', a, ['4827', 'red', 'blue'])
    chat = a + [{'role': 'assistant', 'content': m.get('content') or ''}]
    m = rec('follow_up', chat + U('Is the circle left or right of the square? One word.'), ['left'])
    m = rec('second_image', chat + [{'role': 'user', 'content': [B, T('And in this new image? ' + q)]}], ['9316', 'green', 'orange'])
    chat += [{'role': 'user', 'content': [B, T('And in this new image? ' + q)]}, {'role': 'assistant', 'content': m.get('content') or ''}]
    rec('compare', chat + U('Which number was in the first image? Reply with the number only.'), ['4827'])
    # the marker with images: long system prompt, then a different image or question
    rec('long_system_a', SYS(3000) + a, ['4827', 'red', 'blue'])
    rec('long_system_b', SYS(3000) + [{'role': 'user', 'content': [B, T(q)]}], ['9316', 'green', 'orange'])
    rec('long_system_text', SYS(3000) + U('What is 17*3? Reply with the number.'), ['51'])
    rec('two_images', [{'role': 'user', 'content': [A, B, T('Add the two numbers written in these images. Reply with the two numbers and the sum.')]}], ['4827', '9316', '14143'], n=1024)
    p = text(13000); cut = len(p) // 2
    rec('needle_after_images', U(p[:cut] + '\nThe vault code is 7391.\n' + p[cut:] + '\nWhat is the vault code? Reply with the number only.'), ['7391'])
    return out

READ = {'type': 'function', 'function': {'name': 'read_file', 'description': 'Read one part of the project source', 'parameters': {'type': 'object', 'properties': {'part': {'type': 'integer'}}, 'required': ['part']}}}
CODES = {2: 'amber 5512', 7: 'cobalt 8037', 12: 'maple 2946', 17: 'quartz 6671', 22: 'falcon 1385', 27: 'willow 9204'}
QS = ['what does it do', 'name one bug or weak point', 'which function is the most complex', 'suggest one test', 'which error cases are handled', 'suggest one better name']

def long(arm, log):
    """An agent-like chat: 30 parts of real source read through a tool, about 100K tokens. Stops a reply half-way every 6th turn, leaves for another chat once."""
    src = ''.join(p.read_text() for p in sorted((R / 'src').rglob('*.rs')))[:30 * 9500]; parts = [src[i:i + 9500] for i in range(0, len(src), 9500)]
    msgs = [{'role': 'system', 'content': 'You review source code. Read a part with the tool, then answer in at most four sentences. Remember any project code you see.'}]
    rows, bad, t0 = [], [], time.monotonic()
    def step(name, m, t, ok=True):
        t.update(turn=name, vram=b.vram(), avail=b.avail(), s=round(time.monotonic() - t0), ok=bool(ok and h.clean(m))); rows.append(t)
        if not t['ok']: bad.append([name, m])
        print(arm, json.dumps(t), flush=True)
    for i, part in enumerate(parts, 1):
        msgs += U(f'Read part {i} with the tool, then tell me: {QS[i % len(QS)]}?')
        m, t = ask(msgs, tools=[READ], tool_choice='auto'); c = h.calls(m); step(f'{i} call', m, t, len(c) == 1 and c[0][1].get('part') == i)
        call = m.get('tool_calls') or [{'id': 'abcdef123', 'type': 'function', 'function': {'name': 'read_file', 'arguments': json.dumps({'part': i})}}]
        msgs.append({'role': 'assistant', 'content': m.get('content') or '', 'tool_calls': call[:1]})
        note = f'\n// PROJECT CODE {CODES[i].split()[0]} = {CODES[i].split()[1]}\n' if i in CODES else ''
        msgs.append({'role': 'tool', 'tool_call_id': call[0]['id'], 'content': part[:4700] + note + part[4700:]})
        if i % 6 == 0:  # the user presses stop
            body = {'messages': msgs, 'tools': [READ], 'temperature': 0, 'max_tokens': 768, 'stream': True}
            with urllib.request.urlopen(urllib.request.Request(h.URL, json.dumps(body).encode(), {'Content-Type': 'application/json'}), timeout=600) as r:
                for k, _ in zip(range(40), r): pass
        m, t = ask(msgs, tools=[READ]); step(f'{i} answer', m, t, (m.get('content') or '').strip())
        msgs.append({'role': 'assistant', 'content': m.get('content') or 'Noted.'})
        if i == 20:
            m, t = ask(U('What is 17*3? Reply with the number.')); step('other chat', m, t, '51' in (m.get('content') or ''))
    m, t = ask(msgs + U('List every PROJECT CODE you saw, with its name and number.'), 2000, tools=[READ]); s = (m.get('content') or '').lower()
    found = [c for c in CODES.values() if c.split()[0] in s and c.split()[1] in s]; step('codes', m, t, len(found) == 6)
    print(arm, f'codes {len(found)}/6, bad steps {len(bad)}, {len(parts)} parts, {rows[-1]["s"]} s', flush=True)
    return {'ok': {'ok': not bad}, 'rows': rows, 'bad': bad, 'found': found}

if __name__ == '__main__':
    mode = sys.argv[1]
    for arm in sys.argv[2:]:
        p, log = start(mode, arm); res = None
        try: res = long(arm, log) if mode == 'long' else {'tools': tools, 'vision': vision}[mode](arm)
        except Exception as e: print(arm, mode, 'STOPPED', repr(e), 'server exit', p.poll(), flush=True)
        finally: alive = p.poll() is None; stop(p)
        t = log.read_text(errors='replace')
        errs = [l[:200] for l in t.splitlines() if re.search(r'illegal|out of memory|CUDA error|GGML_ASSERT|failed to (?!open)|abort', l, re.I)]
        print(arm, mode, 'server alive at end:', alive, '| pins', re.findall(r'pinned=partial host_buf=(\S+)', t)[:1], '| slots', re.findall(r'(\d+) slots', t)[:2], '| error lines', len(errs), errs[:4], flush=True)
        if res and mode != 'long': print(arm, mode, sum(v['ok'] for v in res.values()), 'of', len(res), 'passed', flush=True)
        (OUT / f'{mode}.{arm}.json').write_text(json.dumps(res, indent=1, default=str))
