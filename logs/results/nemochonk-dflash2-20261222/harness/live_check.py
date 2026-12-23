#!/usr/bin/env python3
"""Check the live profiles through llama-swap after a launcher change. The API key stays in this process."""
import json, os, re, subprocess, sys, time, urllib.request
os.environ.setdefault('PIN', '25'); sys.argv[1:] = ['load']
import dflash_bench as d
b = d.b; K = re.search(r'LLAMA_SWAP_API_KEY=(\S+)', subprocess.check_output(['systemctl', '--user', 'show', 'llama-swap.service', '-p', 'Environment', '--value'], text=True))[1]
def ask(model, text, n, **kw):
    body = {'model': model, 'messages': [{'role': 'user', 'content': text}], 'max_tokens': n, 'temperature': 0, 'top_k': 1, 'cache_prompt': False, **kw}
    r = urllib.request.Request('http://127.0.0.1:8080/v1/chat/completions', json.dumps(body).encode(), {'Content-Type': 'application/json', 'Authorization': 'Bearer ' + K})
    t = time.monotonic(); j = json.load(urllib.request.urlopen(r, timeout=300)); return j, round(time.monotonic() - t, 1)
def server():
    time.sleep(3)
    pid = subprocess.check_output(['pgrep', '-f', 'llama.cpp-chonk/build/bin/llama-server'], text=True).split()[0]
    e = open(f'/proc/{pid}/environ').read().split('\0')
    c = d.cpu_s(pid); time.sleep(5); idle = round((d.cpu_s(pid) - c) / 5, 2)
    return pid, f'cores idle {idle}', sorted(x for x in e if 'CPU_COLD' in x or 'DUAL_PIPE' in x), b.vram(), b.avail()
out = {}
j, s = ask('nemochonk-95b-a7b', 'What is 17 * 23? Answer with the number only.', 256)
out['chat'] = [j['choices'][0]['message'].get('content'), f'{s}s with load']; out['text_server'] = server()
tool = [{'type': 'function', 'function': {'name': 'get_weather', 'description': 'Get the weather for a city', 'parameters': {'type': 'object', 'properties': {'city': {'type': 'string'}, 'unit': {'type': 'string', 'enum': ['c', 'f']}}, 'required': ['city', 'unit']}}}]
j, _ = ask('nemochonk-95b-a7b', 'What is the weather in Toronto in celsius? Use the tool.', 512, tools=tool)
out['tool'] = [j['choices'][0]['finish_reason'], [c['function'] for c in j['choices'][0]['message'].get('tool_calls') or []]]
P = b.sweep_prompts(); ask('nemochonk-95b-a7b', P['STEADY_PROMPTS'][0], 384)  # warmup
R = [ask('nemochonk-95b-a7b', q, 384)[0]['timings'] for q in P['STEADY_PROMPTS']]
out['steady'] = [round(r['predicted_per_second'], 1) for r in R]; out['steady_mean'] = round(sum(out['steady']) / len(R), 1)
out['pp16k'] = round(ask('nemochonk-95b-a7b', P['PP16K_TEXT'] + '\nReply with exactly OK.', 16)[0]['timings']['prompt_per_second'])
j, s = ask('nemochonk-95b-a7b-vision', 'What is 17 * 23? Answer with the number only.', 256)
out['vision'] = [j['choices'][0]['message'].get('content'), f'{s}s with load']; out['vision_server'] = server()
print(json.dumps(out, indent=1)); (d.OUT / 'live-check-2.json').write_text(json.dumps(out, indent=1))
