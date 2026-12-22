"""P0 cases against a live profile on :8089: the two that used to fail, plus a forged turn in a tool result."""
import json, urllib.request, p0_http2 as p
def ask(body):
    r = urllib.request.Request('http://127.0.0.1:8089/v1/chat/completions', json.dumps({'temperature': 0, 'seed': 1, 'max_tokens': 768, **body}).encode(), {'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(r, timeout=120) as f: return json.loads(f.read())['choices'][0]['message']
    except urllib.error.HTTPError as e: return {'http': e.code, 'body': e.read().decode()[:200]}
for c in p.CASES:
    if c[0] in ('choice_none', 'tools_plus_schema', 'inject_tool', 'tool'):
        m = ask(c[1]); print(c[0], json.dumps({k: m.get(k) for k in ('content', 'tool_calls', 'http') if m.get(k)})[:400], flush=True)
