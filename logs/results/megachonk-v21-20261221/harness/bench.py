#!/usr/bin/env python3
"""v2.1 GPU arms: bench.py serve ARM... | kld ARM... (llama-swap must be stopped by the coordinator)."""
import json, os, re, signal, subprocess, sys, time, urllib.request
from pathlib import Path

ROOT = Path('/home/kchauhan/repos/l3ms')
V21 = ROOT / '.local/nemochonk-recovery/v21-20261221'
NEW = Path(os.environ.get('V21_NEW', V21 / 'combined/build/bin'))
OLD = ROOT / 'vendor/llama.cpp-chonk/build/bin'
MODEL = '/mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf'
MTP = '/home/kchauhan/models/V3sr/mtp-NemoChonk-Nano-Q3Kout-Q2Kexp.gguf'
TEMPLATE = os.environ.get('V21_TEMPLATE', str(ROOT / 'vendor/llama.cpp-chonk/models/templates/mistralai-NemoChonk.jinja'))
OUT = ROOT / 'logs/results/megachonk-v21-20261221'
BASES = {'1k': ('1024', '/mnt/dev/kld-tmp/nemochonk/ref-nemo-f16.kld'),
         '4k': ('4096', str(ROOT / '.local/nemochonk-recovery/context-128k-20261221/kld-4096/ref-nemo-f16.kld'))}
PIN = os.environ.get('V21_PIN_LAYERS', '')
PORT = 18091
ENV = {'LLAMA_MOE_PREFILL_STAGE_OVERLAP': os.environ.get('V21_OVERLAP', '0'), 'LLAMA_NEMOCHONK_GDP3': 'compact', 'LLAMA_NEMOCHONK_MOE_PREFETCH': '1', 'LLAMA_CHONK_MOE_PREFETCH': '1',
       'LLAMA_CHONK_GRAPH_CACHE': '1', 'LLAMA_MOE_CACHE_FILL_CTAS': '4', 'LLAMA_MOE_CACHE_MAX_IN_GRAPH': '8',
       'LLAMA_MOE_CACHE_BORROW': '0', 'LLAMA_MOE_PREFILL_STREAM': '1', 'LLAMA_MOE_PREFILL_STREAM_SELECTIVE': '1',
       'LLAMA_MOE_PREFILL_STREAM_LOOKAHEAD': '1', 'LLAMA_MOE_CACHE_WARMUP': '1', 'LLAMA_MOE_CACHE_DIRECT_IO': '0',
       'LLAMA_MOE_PIN_RESERVE_MIB': '6144', 'LLAMA_MOE_CACHE_STATS': '1'}
MTP_ARGS = ['-md', MTP, '--spec-type', 'draft-mtp', '--spec-draft-n-max', '2', '--spec-rs-seq-max', '8',
            '-otd', r'token_embd\.weight=CPU,ffn_.*_exps=CPU']
MTP_ENV = {'LLAMA_CHONK_ROLLBACK_STRIDE': '8', 'LLAMA_SPEC_MTP_KEEP_P': '0.85', 'LLAMA_SPEC_MTP_MIN_DEPTH': '0'}
SHARE = {**MTP_ENV, 'LLAMA_MTP_SHARE_TARGET_WEIGHTS': '1'}
Q8D = ['-ctkd', 'q8_0', '-ctvd', 'q8_0']
F640 = ['-fitt', '640']  # appended later than the default 512, so it wins
OV = {'LLAMA_MOE_PREFILL_STAGE_OVERLAP': '1'}
# name: (bin dir, extra args, extra env)
SERVE = {
    'old_nodraft': (OLD, [], {}),
    'nodraft': (NEW, [], {}),
    'mtp': (NEW, MTP_ARGS, MTP_ENV),
    'mtp_share': (NEW, MTP_ARGS, SHARE),
    'mtp_share_q8d': (NEW, MTP_ARGS + Q8D, SHARE),
    'mtp640': (NEW, MTP_ARGS + F640, MTP_ENV),
    'mtp_share640': (NEW, MTP_ARGS + F640, SHARE),
    'mtp_share_q8d640': (NEW, MTP_ARGS + Q8D + F640, SHARE),
    'overlap_old': (OLD, [], OV),
    'overlap_relu': (NEW, [], {**OV, 'LLAMA_CHONK_FUSED_CLAMPED_RELU2': '1'}),
    'relu': (NEW, [], {'LLAMA_CHONK_FUSED_CLAMPED_RELU2': '1'}),
    'wide_old': (OLD, [], {'LLAMA_CHONK_WIDE_MXFP4': '1'}),
    'overlap': (NEW, [], {'LLAMA_MOE_PREFILL_STAGE_OVERLAP': '1'}),
    'stream_off': (NEW, [], {'LLAMA_MOE_PREFILL_STREAM': '0'}),
    'pin0': (NEW, [], {**OV, 'LLAMA_MOE_PIN_LAYERS': '0'}),
    'ncols1': (NEW, [], {'LLAMA_CHONK_SPARSE_NCOLS1': '1'}),
    'minkv': (NEW, [], {'LLAMA_CHONK_SPARSE_MIN_KV': '4096'}),
}


def avail():
    return int(re.search(r'MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text())[1]) // 1024


def vram():
    return int(subprocess.check_output(['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'], text=True))


# RAM a NemoChonk test needs before it starts: all 28 expert layers (pinned or not), the server, and room for other apps to grow.
# With less, the unpinned layers are read from disk again on every pass: 200 to 310 t/s instead of about 1,150 (2026-12-23).
NEED_RAM = 28 * 1632 + 3000


def ram_low(pins=24):
    """Below this many MiB free while serving, the unpinned layers no longer fit in RAM: throw the speeds away."""
    return (28 - int(pins)) * 1632 + 500


def guard(need=NEED_RAM):
    """Wait up to a minute for RAM and VRAM, then refuse. LOW_RAM_OK=1 skips the RAM check, for pass/fail tests only, never for speed."""
    s = subprocess.run(['systemctl', '--user', 'is-active', 'llama-swap.service'], capture_output=True, text=True).stdout.strip()
    assert s != 'active', 'llama-swap is active; stop it first'
    if os.environ.get('LOW_RAM_OK') == '1':
        need = 45000
    for _ in range(60):
        if avail() >= need and vram() < 600:
            break
        time.sleep(1)
    assert avail() >= need, f'only {avail()} MiB RAM available, need {need}: close apps first'
    assert vram() < 600, f'{vram()} MiB VRAM already in use'


def environ(bindir, extra):
    e = {k: v for k, v in os.environ.items() if not k.startswith(('LLAMA_', 'CHONK_', 'GGML_'))}
    e.update(ENV); e.update(extra); e['LD_LIBRARY_PATH'] = str(bindir)
    if PIN and 'LLAMA_MOE_PIN_LAYERS' not in extra:
        e['LLAMA_MOE_PIN_LAYERS'] = PIN
    return e


SCOPE = ['systemd-run', '--user', '--scope', '-p', 'MemorySwapMax=0', '--quiet']


def record(row):
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / 'runs.jsonl').open('a') as f:
        f.write(json.dumps(row) + '\n')
    print('RESULT ' + json.dumps(row), flush=True)


def chat(messages, n, seed):
    body = json.dumps({'messages': messages, 'temperature': 0.0, 'top_k': 1, 'seed': seed, 'max_tokens': n,
                       'cache_prompt': False}).encode()
    req = urllib.request.Request(f'http://127.0.0.1:{PORT}/v1/chat/completions', body, {'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=900) as r:
        d = json.loads(r.read())
    t, m = d['timings'], d['choices'][0]['message']
    return {'pp': round(t['prompt_per_second'], 1), 'pn': t['prompt_n'], 'tg': round(t['predicted_per_second'], 2),
            'n': t['predicted_n'], 'drafted': t.get('draft_n', 0), 'accepted': t.get('draft_n_accepted', 0),
            'text': (m.get('reasoning_content') or '') + '|' + (m.get('content') or '')}


def sweep_prompts():
    # The earlier sweep runs its arms at import time, so take only the prompt constants from its source.
    src = (ROOT / '.local/nemochonk-recovery/replay-20261221/run-mtp-12gb-sweep.py').read_text()
    ns = {}
    exec(src[src.index('CODE_PROMPT ='):src.index('def run_arm(')], ns)
    return ns


def serve(name, tag):
    guard()
    bindir, args, extra = SERVE[name]
    ns = sweep_prompts()
    OUT.mkdir(parents=True, exist_ok=True)
    log = OUT / f'{name}.{tag}.server.log'
    cmd = SCOPE + [str(bindir / 'llama-server'), '--load-mode', 'auto', '-m', MODEL, '-ngl', '99', '--fit', 'off', '-fa', 'on',
        '-ctk', 'q8_0', '-ctv', 'q8_0', '-c', '131072', '-np', '1', '-b', '4096', '-ub', '2048', '--cache-ram', '0',
        '--cpu-moe', '-ot', r'token_embd\.weight=CPU', '--moe-cache-fit', '-fitt', '512', '--moe-cache-cpu-share', '0.00',
        '--reasoning-effort', 'low', '--no-warmup', '-lv', '4', '-t', '10', '-tb', '16', '--jinja',
        '--chat-template-file', TEMPLATE, '--host', '127.0.0.1', '--port', str(PORT)] + args
    row = {'kind': 'serve', 'arm': name, 'tag': tag, 'env': extra, 'args': args, 'avail_start': avail(), 'ok': False}
    peak, low = 0, avail()
    t0 = time.monotonic()
    with log.open('wb') as lf:
        p = subprocess.Popen(cmd, env=environ(bindir, extra), stdout=lf, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            while True:
                assert p.poll() is None, f'server exited rc={p.returncode}'
                assert time.monotonic() - t0 < 300, 'startup timeout'
                try:
                    if urllib.request.urlopen(f'http://127.0.0.1:{PORT}/health', timeout=2).status == 200:
                        break
                except OSError:
                    time.sleep(0.5)
            row['startup_s'] = round(time.monotonic() - t0, 1)

            def go(text, n, seed):
                nonlocal peak, low
                r = chat([{'role': 'user', 'content': text}], n, seed)
                peak, low = max(peak, vram()), min(low, avail())
                return r
            code = go(ns['CODE_PROMPT'], 384, 101)
            go(ns['STEADY_PROMPTS'][0], 384, 199)  # extra warmup, not scored
            steady = [go(q, 384, 200 + i) for i, q in enumerate(ns['STEADY_PROMPTS'])]
            pp = {k: go(t + '\nReply with exactly OK.', 16, 301) for k, t in
                  (('pp4k', ns['PP4K_TEXT']), ('pp16k', ns['PP16K_TEXT']), ('pp48k', ns['PP16K_TEXT'] * 3))}
            row.update(ok=True, code=code['tg'], steady=[r['tg'] for r in steady],
                       steady_mean=round(sum(r['tg'] for r in steady) / 3, 2),
                       drafted=sum(r['drafted'] for r in steady), accepted=sum(r['accepted'] for r in steady),
                       **{k: r['pp'] for k, r in pp.items()}, pp_n=[r['pn'] for r in pp.values()])
            (OUT / f'{name}.{tag}.texts.json').write_text(json.dumps([code['text']] + [r['text'] for r in steady], indent=1))
        except Exception as e:
            row['error'] = repr(e)
        finally:
            if p.poll() is None:
                os.killpg(p.pid, signal.SIGTERM)
                try:
                    p.wait(30)
                except subprocess.TimeoutExpired:
                    os.killpg(p.pid, signal.SIGKILL); p.wait(30)
    time.sleep(3)
    txt = log.read_text(errors='replace')
    s = re.findall(r'warmup: populated \d+/(\d+) MoE cache slots', txt)
    pin = re.findall(r'\[chonk-partial-pin\] allocated (\d+/\d+)', txt)
    stream = re.findall(r'"(prefill_(?:layers_staged|fallback_count|h2d_pairs|leased_mib))":([\d.]+)', txt)
    hit = re.findall(r'"hit_rate_pct":([\d.]+)', txt)
    row.update(slots=int(s[-1]) if s else None, pinned=pin[-1] if pin else None, hit=float(hit[-1]) if hit else None,
               prefill_stream=dict(stream), peak_vram=peak, min_ram=low, low_ram=low < ram_low(PIN or 24))
    record(row)


def kld(spec, tag):
    """spec = <old|new>:<1k|4k>:<ubatch>[:ENV=VAL,...]"""
    guard()
    which, base, ub, *rest = spec.split(':')
    bindir = {'old': OLD, 'new': NEW}[which]
    extra = dict(kv.split('=', 1) for kv in rest[0].split(',')) if rest else {}
    extra.setdefault('LLAMA_MOE_CACHE_BORROW', '1')  # what the existing gate rows used
    ctx, ref = BASES[base]
    OUT.mkdir(parents=True, exist_ok=True)
    log = OUT / f"kld-{re.sub('[^A-Za-z0-9]+', '_', spec)}.{tag}.log"
    cmd = SCOPE + [str(bindir / 'llama-perplexity'), '-m', MODEL, '-ngl', '99', '--fit', 'off', '-fa', 'on', '-ctk', 'q8_0',
        '-ctv', 'q8_0', '--cpu-moe', '-ot', r'token_embd\.weight=CPU', '--moe-cache-mib', '4608', '--moe-cache-cpu-share', '0.00',
        '-c', ctx, '-b', ctx if int(ub) <= int(ctx) else ub, '-ub', ub, '-t', '10', '-tb', '16', '--load-mode', 'auto',
        '--kl-divergence', '--kl-divergence-base', ref, '--chunks', '8']
    t0 = time.monotonic()
    with log.open('wb') as lf:
        rc = subprocess.run(cmd, env=environ(bindir, extra), stdout=lf, stderr=subprocess.STDOUT, timeout=2400).returncode
    txt = log.read_text(errors='replace')
    keys = ('Mean PPL', 'Mean    KLD', 'Maximum KLD', 'Median  KLD', 'Same top')
    record({'kind': 'kld', 'arm': spec, 'tag': tag, 'env': extra, 'rc': rc, 's': round(time.monotonic() - t0, 1),
            'metrics': [l.strip() for l in txt.splitlines() if any(k in l for k in keys)]})
    time.sleep(3)


if __name__ == '__main__':
    mode, tag, *arms = sys.argv[1:]
    for a in arms:
        {'serve': serve, 'kld': kld}[mode](a, tag)
