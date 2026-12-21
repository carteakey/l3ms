#!/usr/bin/env python3
"""Live router probe above NemoChonk's former 6K/21K rejection point."""
import json
import re
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path('/home/kchauhan/repos/l3ms')
OUT = ROOT / '.local/nemochonk-recovery/context-128k-20261221/live-long-probe-result.json'
KEY_FILE = Path('/home/kchauhan/.config/systemd/user/llama-swap.service.d/api-key.conf')
MODEL = 'nemochonk-95b-a7b'
CODE = 'ZEBRA-7241'
CORPUS = (ROOT / 'logs/results/qwen4-kld-20261209/corpus.txt').read_text()
KEY_TEXT = KEY_FILE.read_text()
match = re.search(r'Environment=LLAMA_SWAP_API_KEY=([^\s]+)', KEY_TEXT)
assert match, 'router API key not found'
KEY = match.group(1).strip().strip('"')
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def post(path, payload, timeout=300):
    request = urllib.request.Request(
        'http://127.0.0.1:8080' + path,
        data=json.dumps(payload).encode(),
        headers={'Content-Type': 'application/json', 'Authorization': f'Bearer {KEY}'},
    )
    try:
        with OPENER.open(request, timeout=timeout) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        body = error.read(1000).decode(errors='replace')
        raise RuntimeError(f'HTTP {error.code} from {path}: {body}') from error


def upstream(path, payload, timeout=300):
    return post(f'/upstream/{MODEL}{path}', payload, timeout)


def avail_mib():
    for line in Path('/proc/meminfo').read_text().splitlines():
        if line.startswith('MemAvailable:'):
            return int(line.split()[1]) // 1024
    return 0


def gpu_mib():
    return int(subprocess.check_output([
        'nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'
    ], text=True).strip().splitlines()[0])


def make_content(chars):
    base = (CORPUS + '\n') * (chars // max(1, len(CORPUS) + 1) + 1)
    base = base[:chars]
    cut = int(len(base) * 0.5)
    if 0 < cut < len(base) and not base[cut - 1].isspace() and not base[cut].isspace():
        cut = base.rfind('\n', 0, cut)
        if cut < 0:
            cut = int(len(base) * 0.5)
    needle = f'\nThe secret code is {CODE}.\n'
    question = '\nWhat is the exact secret code? Reply with only the code.\n'
    return base[:cut] + needle + base[cut:] + question


def token_count(content):
    messages = [{'role': 'user', 'content': content}]
    templated = upstream('/apply-template', {'messages': messages}, timeout=120)['prompt']
    tokens = upstream('/tokenize', {
        'content': templated, 'add_special': False, 'parse_special': True,
    }, timeout=180)['tokens']
    return len(tokens), templated


def main():
    chars = 78043  # The isolated 22K run produced 21,999 tokens at this size.
    content = make_content(chars)
    tokens, templated = token_count(content)
    for _ in range(3):
        if 21112 < tokens < 24000:
            break
        chars = max(1000, int(chars * 22000 / tokens))
        content = make_content(chars)
        tokens, templated = token_count(content)
    assert 21112 < tokens < 131072, f'unexpected live prompt size: {tokens}'
    needle_char = content.find(f'The secret code is {CODE}.')
    needle_templated_char = templated.find(f'The secret code is {CODE}')
    assert needle_char >= 0 and needle_templated_char >= 0

    result = {
        'model': MODEL,
        'content_chars': len(content),
        'prompt_tokens': tokens,
        'needle_char_offset': needle_char,
        'needle_approx_fraction': needle_char / len(content),
        'avail_start_mib': avail_mib(),
        'max_tokens': 256,
        'sampling_overrides': {},
        'greedy_argmax_flags': False,
    }
    minimum = [result['avail_start_mib']]
    peak = [gpu_mib()]
    stop = threading.Event()

    def watch():
        while not stop.is_set():
            minimum[0] = min(minimum[0], avail_mib())
            peak[0] = max(peak[0], gpu_mib())
            time.sleep(0.5)

    thread = threading.Thread(target=watch, daemon=True)
    thread.start()
    started = time.monotonic()
    try:
        response = post('/v1/chat/completions', {
            'model': MODEL,
            'messages': [{'role': 'user', 'content': content}],
            'max_tokens': 256,
        }, timeout=300)
    finally:
        stop.set()
        thread.join(timeout=2)
    result['elapsed_s'] = round(time.monotonic() - started, 3)
    message = response['choices'][0]['message']
    content_out = message.get('content') or ''
    reasoning_out = message.get('reasoning_content') or ''
    result.update({
        'response_model': response.get('model'),
        'content': content_out[:500],
        'has_reasoning': bool(reasoning_out),
        'reasoning_excerpt': reasoning_out[:2000],
        'reasoning_tail': reasoning_out[-1000:],
        'needle_in_reasoning': CODE in reasoning_out,
        'needle_in_final_content': CODE in content_out,
        'final_content_empty': not bool(content_out),
        'needle_found': CODE in content_out or CODE in reasoning_out,
        'retrieval_criterion': 'exact code in final content or reasoning_content, matching long_context_test.py',
        'usage': response.get('usage'),
        'timings': response.get('timings'),
        'min_avail_mib': minimum[0],
        'peak_vram_mib': peak[0],
        'avail_end_mib': avail_mib(),
    })
    OUT.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))
    assert result['needle_found'], 'needle missing from live response'
    assert result['prompt_tokens'] > 21112


if __name__ == '__main__':
    main()
