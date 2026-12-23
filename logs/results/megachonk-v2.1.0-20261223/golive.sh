#!/usr/bin/env bash
# Restart the router, then check text, a tool call and an image on the live NemoChonk profiles, then bring Qwen4 back.
cd /home/kchauhan/repos/l3ms; C=maintenance/l3ms-ctl.sh
$C restart; sleep 45   # Qwen4 preload
engine() { p=$(nvidia-smi --query-compute-apps=pid,name --format=csv,noheader | grep llama-server | cut -d, -f1); readlink "/proc/$p/exe"; tr '\0' '\n' < "/proc/$p/environ" | grep -E '^(CHONK_DUAL|LLAMA_MOE_CACHE_BORROW|LLAMA_MOE_PIN_RESERVE)'; }
$C wake nemochonk-95b-a7b; engine; $C smoke nemochonk-95b-a7b
.venv-comfy/bin/python - text <<'P'
import sys; sys.path.insert(0, 'logs/results/megachonk-v2.1.0-20261223/prelive'); import prelive as p
p.h.URL = 'http://127.0.0.1:8089/v1/chat/completions'
for q in ('Paris', 'Oslo'):
    m, t = p.ask(p.SYS(3000) + p.U(f'What is the weather in {q}? Use the tool.'), tools=[p.h.WX]); print('tool', p.h.calls(m), t)
m, t = p.ask(p.U('Explain in about 300 words how a bicycle stays upright.'), 500); print('write', t)
P
$C wake nemochonk-95b-a7b-vision; engine
.venv-comfy/bin/python - vision <<'P'
import sys; sys.path.insert(0, 'logs/results/megachonk-v2.1.0-20261223/prelive'); import prelive as p
p.h.URL = 'http://127.0.0.1:8089/v1/chat/completions'
m, t = p.ask([{'role': 'user', 'content': [p.picture('4827', 'red', 'blue'), {'type': 'text', 'text': 'What number is written, and what colour is the circle?'}]}]); print('image', m.get('content'), t)
P
$C wake qwen4-35b-a3b; $C smoke qwen4-35b-a3b
