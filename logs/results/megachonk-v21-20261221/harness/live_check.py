#!/usr/bin/env python3
"""Live check of a woken NemoChonk profile on :8089: long prompts, tool call, optional image."""
import base64, json, re, subprocess, sys, urllib.request
from pathlib import Path
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent))
import bench as b
name, image = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None
P = b.sweep_prompts(); rows = {}; peak = 0; low = 10**6


def ask(label, content, n=32, **kw):
    global peak, low
    body = {'messages': [{'role': 'user', 'content': content}], 'temperature': 0, 'max_tokens': n, 'cache_prompt': False, **kw}
    req = urllib.request.Request('http://127.0.0.1:8089/v1/chat/completions', json.dumps(body).encode(), {'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=300) as r:
        d = json.loads(r.read())
    t, m = d['timings'], d['choices'][0]['message']
    peak, low = max(peak, b.vram()), min(low, b.avail())
    rows[label] = {'pn': t['prompt_n'], 'pp': round(t['prompt_per_second'], 1), 'n': t['predicted_n'], 'tg': round(t['predicted_per_second'], 2),
                   'content': (m.get('content') or '')[:300], 'tools': [c['function'] for c in m.get('tool_calls') or []]}
    print(label, json.dumps(rows[label]), flush=True)


needle = 'The vault code is 7391. '
ask('needle_14k', P['PP16K_TEXT'][:40000] + needle + P['PP16K_TEXT'][40000:] + '\nWhat is the vault code? Reply with the number only.', 256)
ask('pp41k', P['PP16K_TEXT'] * 3 + '\nReply with exactly OK.', 16)
if image:
    url = 'data:image/png;base64,' + base64.b64encode(Path(image).read_bytes()).decode()
    img = [{'type': 'image_url', 'image_url': {'url': url}}, {'type': 'text', 'text': 'Describe this image in two sentences.'}]
    ask('image', img, 400)
    ask('needle_after_image', P['PP16K_TEXT'][:40000] + needle + P['PP16K_TEXT'][40000:] + '\nWhat is the vault code? Reply with the number only.', 256)
    ask('image_again', img, 400)
ask('decode', P['STEADY_PROMPTS'][0], 384)
row = {'kind': 'live', 'arm': name, 'peak_vram': peak, 'min_ram': low, 'rows': rows}
with (b.OUT / 'live.jsonl').open('a') as f:
    f.write(json.dumps(row) + '\n')
print('peak_vram', peak, 'min_ram', low)
