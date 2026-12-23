#!/usr/bin/env python3
"""How much of a chat is read again, with and without the user-message marker (llama.cpp#35511): reuse_test.py TAG ARM...
Arms: base, marker, next. Run through maintenance/gpu-slot.sh --router-down. Serving settings, CPU/PCIe split on, same pins."""
import json, os, signal, subprocess, sys, time, urllib.request
from pathlib import Path
R = Path('/home/kchauhan/repos/l3ms'); OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(R / 'logs/results/nemochonk-dflash2-20261222/harness'))
tag, arms = sys.argv[1], sys.argv[2:]; sys.argv[1:] = ['load']  # import the bench without running arms
import dflash_bench as d
b = d.b
V = R / 'vendor/llama.cpp-chonk-dflash2/build'  # one build folder, so the GPU library is identical in all arms
# base = 5355c51 (the live commit), marker = + parser marker, next = + llama.cpp#25592
BIN = {'base': V / 'bin-5355c51', 'marker': V / 'bin-marker', 'next': V / 'bin-next',
       'split': V / 'bin-split',    # marker, but only after 1,024 tokens
       'split2': V / 'bin-split2'}  # marker, but only 1,024 tokens after the last checkpoint
ENV = {**d.COLDS['cd50t4'], 'LLAMA_CHONK_CPU_COLD_PIN': '0', 'LLAMA_NEMOCHONK_PARSER': '1'}
QS = ['Name one bug in the code above and explain it briefly.', 'Which function above is the slowest, and why?', 'Suggest a better name for one function above.']
TALK = ['Tell me about the history of the bicycle.', 'What changed after 1900?', 'How do gears work on a modern one?', 'Which materials are used for frames?', 'What should a beginner buy?']

def ask(msgs, n, cache):
    body = {'messages': msgs, 'temperature': 0, 'top_k': 1, 'seed': 7, 'max_tokens': n, 'cache_prompt': cache}
    r = urllib.request.Request(f'http://127.0.0.1:{b.PORT}/v1/chat/completions', json.dumps(body).encode(), {'Content-Type': 'application/json'})
    j = json.load(urllib.request.urlopen(r, timeout=900)); t, m = j['timings'], j['choices'][0]['message']
    return {'read': t['prompt_n'], 'cached': t.get('cache_n'), 'read_ms': round(t['prompt_ms']), 'tg': round(t['predicted_per_second'], 1)}, m

U = lambda t: {'role': 'user', 'content': t}
S = lambda t: {'role': 'system', 'content': t}

def scenarios():
    out, texts = {}, []
    ask([U(d.PROMPTS['chat'])], 128, False); ask([U(d.PROMPTS['code'])], 128, False)  # warmup
    def rec(k, msgs, n, cache):
        r, m = ask(msgs, n, cache); out.setdefault(k, []).append(r)
        texts.append([k, m.get('reasoning_content'), m.get('content')]); return m
    if os.environ.get('ONLY') == 'cost':  # the two costs in question, more samples
        for i in range(8): rec('new_system_3k', [S(f'v{i}\n' + d.CODE * 16), U(QS[0])], 8, False)
        msgs = [S('long chat\n' + d.CODE * 16)]
        for q in TALK * 2:
            msgs.append(U(q)); m = rec('long_turns', msgs, 24, True)
            msgs.append({'role': 'assistant', 'content': m.get('content') or 'Noted.'})
        for q in QS: rec('swap_3k', [S('swap_3k\n' + d.CODE * 16), U(q)], 24, True)
        return out, texts
    # cost side: new prompts, nothing to reuse
    for q in d.PROMPTS.values(): rec('new_short', [U(q)], 24, False)
    for i in range(4): rec('new_system_3k', [S(f'v{i}\n' + d.CODE * 16), U(QS[0])], 8, False)
    rec('new_system_14k', [S('w\n' + d.CODE * 105), U(QS[0])], 8, False)
    # gain side: same long system prompt, different question
    for k, n in (('swap_3k', 16), ('swap_20k', 105)):
        for q in QS: rec(k, [S(f'{k}\n' + d.CODE * n), U(q)], 48, True)
    # the last answer again, without any reuse: does a restored chat read the same?
    rec('swap_3k_fresh', [S('swap_3k\n' + d.CODE * 16), U(QS[-1])], 48, False)
    # normal chat, then the last message is edited, then an older one
    msgs = [S('You are a helpful assistant.')]
    for q in TALK:
        msgs.append(U(q)); m = rec('turns', msgs, 100, True)
        msgs.append({'role': 'assistant', 'content': m.get('content') or ''})
    rec('edit_last', msgs[:-2] + [U('What should an experienced rider buy?')], 32, True)
    rec('edit_older', msgs[:3] + [U('What changed before 1900?')], 32, True)
    return out, texts

for arm in arms:
    d.guard(); bindir = BIN[arm]; row = {'arm': arm, 'tag': tag, 'pin': os.environ['V21_PIN_LAYERS'], 'load_start': os.getloadavg()[0], 'ok': False}
    cmd = b.SCOPE + [str(bindir / 'llama-server'), '--load-mode', 'auto', '-m', b.MODEL, '-ngl', '99', '--fit', 'off', '-fa', 'on',
        '-ctk', 'q8_0', '-ctv', 'q8_0', '-c', '131072', '-np', '1', '-b', '4096', '-ub', '2048', '--cache-ram', '0', '--cpu-moe',
        '-ot', r'token_embd\.weight=CPU', '--moe-cache-fit', '-fitt', '512', '--moe-cache-cpu-share', '0.00', '--reasoning-effort', 'low',
        '--no-warmup', '-lv', '4', '-t', '10', '-tb', '16', '--jinja', '--chat-template-file', b.TEMPLATE, '--host', '127.0.0.1',
        '--port', str(b.PORT), '--no-chat-input-special']
    with (OUT / f'{arm}.{tag}.server.log').open('wb') as lf:
        p = subprocess.Popen(cmd, env=b.environ(bindir, ENV), stdout=lf, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            t0 = time.monotonic()
            while True:
                assert p.poll() is None and time.monotonic() - t0 < 180, 'server did not start'
                try:
                    if urllib.request.urlopen(f'http://127.0.0.1:{b.PORT}/health', timeout=2).status == 200: break
                except OSError: time.sleep(.5)
            row['results'], texts = scenarios(); row.update(ok=True, avail=b.avail(), load_end=os.getloadavg()[0])
            (OUT / f'{arm}.{tag}.texts.json').write_text(json.dumps(texts, indent=1))
        except Exception as e: row['error'] = repr(e)
        finally:
            if p.poll() is None:
                os.killpg(p.pid, signal.SIGTERM)
                try: p.wait(20)
                except subprocess.TimeoutExpired: os.killpg(p.pid, signal.SIGKILL); p.wait(20)
    time.sleep(3)
    with (OUT / 'runs.jsonl').open('a') as f: f.write(json.dumps(row) + '\n')
    print(arm, tag, row.get('error', 'ok'), flush=True)
    for k, v in row.get('results', {}).items(): print(f'  {k:17}', 'read', [x['read'] for x in v], 'ms', [x['read_ms'] for x in v], flush=True)
