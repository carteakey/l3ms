#!/usr/bin/env python3
"""Why was a 40K chat read again at 200 t/s? reread.py ARM...  Same fixed 20-turn chat on each build, then a short other chat, then the chat again.
Reports disk reads and free RAM for each read. Run through gpu-slot.sh --router-down with TMPROOT set."""
import json, os, re, sys, time
from pathlib import Path
import prelive as p
TAG = os.environ.get('TAG', '')
def io(pid): return int(re.search(r'read_bytes: (\d+)', Path(f'/proc/{pid}/io').read_text())[1]) / 2**20
src = ''.join(f.read_text() for f in sorted((p.R / 'src').rglob('*.rs')))[:20 * 9500]
msgs = [{'role': 'system', 'content': 'You review source code. Answer in one sentence.'}]
for i in range(20):
    msgs += p.U(f'Part {i + 1} of the code:\n' + src[i * 9500:(i + 1) * 9500]) + [{'role': 'assistant', 'content': 'This part defines data types and helpers for the workbench.'}]
msgs = msgs[:-1]
for k, arm in enumerate(sys.argv[1:], 1):
    s, log = p.start('long', arm); rows = []
    try:
        for name, m in (('first', msgs), ('other', p.U('What is 17*3? Reply with the number.')), ('again', msgs)):
            a, d0, t0 = p.b.avail(), io(s.pid), time.monotonic(); _, t = p.ask(m, 24)
            low = min(a, p.b.avail()) < p.b.ram_low(p.PINS['long']); t.update(what=name, low_ram=low, pps=round(t['read'] / t['read_ms'] * 1000), disk_mib=round(io(s.pid) - d0), avail_before=a, avail_after=p.b.avail(), s=round(time.monotonic() - t0)); rows.append(t)
            print(k, arm, json.dumps(t), flush=True)
    finally: p.stop(s)
    batches = len(re.findall(r'prompt processing, n_tokens', log.read_text(errors='replace'))); print(k, arm, 'progress lines', batches, flush=True)
    log.rename(p.OUT / f'reread.{TAG}{k}.{arm}.server.log')
    with (p.OUT / 'reread.jsonl').open('a') as f: f.write(json.dumps({'run': f'{TAG}{k}', 'arm': arm, 'rows': rows}) + '\n')
