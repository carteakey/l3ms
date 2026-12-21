#!/usr/bin/env python3
"""Teacher-like long-context retrieval smoke for an isolated NemoChonk server."""
import argparse
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

if not os.getenv("NC_BENCH_NOSWAP"):
    os.execvp("systemd-run", [
        "systemd-run", "--user", "--scope", "--quiet", "-p", "MemorySwapMax=0",
        "env", "NC_BENCH_NOSWAP=1", sys.executable, "-Bu", sys.argv[0], *sys.argv[1:],
    ])

ROOT = Path('/home/kchauhan/repos/l3ms')
WORK = ROOT / 'logs/results/nemochonk-pin26-20261221'
MODEL = '/mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf'
TEMPLATE = ROOT / 'vendor/llama.cpp-chonk/models/templates/mistralai-NemoChonk.jinja'
CORPUS = (ROOT / 'logs/results/qwen4-kld-20261209/corpus.txt').read_text()
ENV = os.environ.copy()
ENV.update({
    'LLAMA_NEMOCHONK_GDP3': 'compact', 'LLAMA_NEMOCHONK_MOE_PREFETCH': '1',
    'LLAMA_CHONK_MOE_PREFETCH': '1', 'LLAMA_CHONK_GRAPH_CACHE': '1',
    'LLAMA_MOE_CACHE_FILL_CTAS': '4', 'LLAMA_MOE_CACHE_MAX_IN_GRAPH': '8',
    'LLAMA_MOE_CACHE_BORROW': '1', 'LLAMA_MOE_PREFILL_STREAM': '1',
    'LLAMA_MOE_PREFILL_STREAM_SELECTIVE': '1', 'LLAMA_MOE_PREFILL_STREAM_LOOKAHEAD': '1',
    'LLAMA_MOE_CACHE_WARMUP': '1', 'LLAMA_MOE_CACHE_DIRECT_IO': '0',
    'LLAMA_MOE_CACHE_STATS': '1',
})


def avail_mib():
    for line in Path('/proc/meminfo').read_text().splitlines():
        if line.startswith('MemAvailable:'):
            return int(line.split()[1]) // 1024
    return 0


def gpu_mib():
    return int(subprocess.check_output(['nvidia-smi', '--query-gpu=memory.used',
        '--format=csv,noheader,nounits'], text=True).strip().splitlines()[0])


def io_read_bytes(pid):
    for line in Path(f'/proc/{pid}/io').read_text().splitlines():
        if line.startswith('read_bytes:'):
            return int(line.split()[1])
    return 0


def post(url, path, payload, timeout=300):
    req = urllib.request.Request(url + path, data=json.dumps(payload).encode(),
                                 headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--binary', type=Path, required=True)
    ap.add_argument('--name', required=True)
    ap.add_argument('--target-tokens', type=int, required=True)
    ap.add_argument('--needle-frac', type=float, default=0.5)
    ap.add_argument('--ctx', type=int, default=131072)
    ap.add_argument('--ubatch', type=int, default=512)
    ap.add_argument('--moe-mib', type=int, default=4608)
    ap.add_argument('--max-tokens', type=int, default=128)
    ap.add_argument('--request-timeout', type=int, default=1800)
    ap.add_argument('--startup-timeout', type=int, default=180)
    ap.add_argument('--code', default='ZEBRA-7241')
    ap.add_argument('--load-mode', choices=('none', 'auto', 'mmap'), default='none')
    ap.add_argument('--pin-reserve-mib', type=int, default=0)
    ap.add_argument('--pin-layers', type=int, default=0)
    args = ap.parse_args()
    if args.pin_reserve_mib:
        ENV['LLAMA_MOE_PIN_RESERVE_MIB'] = str(args.pin_reserve_mib)
        ENV['LLAMA_MOE_CACHE_DIRECT_IO'] = '0'
    if args.pin_layers:
        ENV['LLAMA_MOE_PIN_LAYERS'] = str(args.pin_layers)
    assert 0.0 < args.needle_frac < 1.0
    assert args.target_tokens + args.max_tokens + 32 <= args.ctx
    assert avail_mib() >= 50000, f'MemAvailable {avail_mib()} MiB < 50000'
    assert subprocess.run(['pgrep', '-c', '-x', 'ardia'], capture_output=True, text=True).stdout.strip() in ('0', ''), 'ardia is running'
    out = WORK / 'long-runs' / args.name
    out.mkdir(parents=True, exist_ok=True)
    assert not (out / 'result.json').exists(), f'refusing to overwrite {out}'
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]
    url = f'http://127.0.0.1:{port}'
    cmd = [str(args.binary), '-m', MODEL, '--host', '127.0.0.1', '--port', str(port),
           '-ngl', '99', '--fit', 'off', '-fa', 'on', '-ctk', 'q8_0', '-ctv', 'q8_0',
           '-np', '1', '--no-warmup', '--cache-ram', '0', '--cpu-moe',
           '-ot', r'token_embd\.weight=CPU', '-t', '10', '-tb', '16', '--jinja',
           '--chat-template-file', str(TEMPLATE), '--reasoning-effort', 'low',
           '-c', str(args.ctx), '-lv', '4', '-b', '4096', '-ub', str(args.ubatch),
           '--load-mode', args.load_mode, '--moe-cache-mib', str(args.moe_mib),
           '--moe-cache-cpu-share', '0.00']
    (out / 'cmd.json').write_text(json.dumps(cmd, indent=2) + '\n')
    receipt_env = {k: v for k, v in ENV.items() if k == 'LD_LIBRARY_PATH' or k.startswith(('LLAMA_', 'NEMOCHONK_'))}
    (out / 'env.json').write_text(json.dumps(receipt_env, indent=2, sort_keys=True) + '\n')
    (out / 'binary.sha256').write_text(subprocess.check_output(['sha256sum', str(args.binary)], text=True))
    log_path = out / 'server.log'
    start = time.monotonic(); peak = [0]; minimum = [avail_mib()]; stop = threading.Event()
    proc = None
    def watch():
        while not stop.is_set():
            try:
                peak[0] = max(peak[0], gpu_mib()); minimum[0] = min(minimum[0], avail_mib())
                if minimum[0] < 3072 and proc is not None and proc.poll() is None:
                    proc.kill()
            except Exception:
                pass
            time.sleep(0.5)
    result = {'name': args.name, 'target_tokens': args.target_tokens,
              'needle_frac': args.needle_frac, 'ctx': args.ctx, 'ubatch': args.ubatch,
              'moe_mib': args.moe_mib, 'load_mode': args.load_mode,
              'pin_reserve_mib': args.pin_reserve_mib, 'pin_layers': args.pin_layers,
              'avail_start_mib': avail_mib()}
    try:
        with log_path.open('w') as lf:
            proc = subprocess.Popen(cmd, cwd=ROOT, env=ENV, stdout=lf, stderr=subprocess.STDOUT)
            threading.Thread(target=watch, daemon=True).start()
            while True:
                if proc.poll() is not None:
                    raise RuntimeError(f'server exited rc={proc.returncode}; see {log_path}')
                if time.monotonic() - start > args.startup_timeout:
                    raise TimeoutError('startup timeout')
                try:
                    with urllib.request.urlopen(url + '/health', timeout=2) as r:
                        if r.status == 200:
                            break
                except Exception:
                    time.sleep(0.5)
            result['startup_s'] = round(time.monotonic() - start, 2)
            result['vram_ready_mib'] = gpu_mib()
            result['io_after_load'] = io_read_bytes(proc.pid)
            print(f"READY {args.name}: {result['startup_s']}s vram={result['vram_ready_mib']}MiB avail={avail_mib()}MiB", flush=True)

            def messages(content):
                return [{'role': 'user', 'content': content}]

            def measure(chars, code):
                # Repeat with newlines so the character/token ratio is stable.
                base = (CORPUS + '\n') * (chars // max(1, len(CORPUS) + 1) + 1)
                base = base[:chars]
                cut = max(0, min(len(base), int(len(base) * args.needle_frac)))
                # Do not split a word at the needle boundary.
                if cut > 0 and cut < len(base) and not base[cut - 1].isspace() and not base[cut].isspace():
                    cut = base.rfind('\n', 0, cut)
                    if cut < 0: cut = int(len(base) * args.needle_frac)
                needle = f'\nThe secret code is {code}.\n'
                question = '\nWhat is the exact secret code? Reply with only the code.\n'
                content = base[:cut] + needle + base[cut:] + question
                templated = post(url, '/apply-template', {'messages': messages(content)}, timeout=120)['prompt']
                toks = post(url, '/tokenize', {'content': templated, 'add_special': False,
                                                'parse_special': True}, timeout=180)['tokens']
                return content, templated, toks

            # Find a character count whose fully templated prompt is just below target.
            sample = CORPUS[:20000]
            sample_n = len(post(url, '/tokenize', {'content': sample, 'add_special': False,
                                                    'parse_special': True}, timeout=60)['tokens'])
            ratio = max(0.01, sample_n / max(1, len(sample)))
            lo = 1000
            hi = max(4000, int(args.target_tokens / ratio * 1.5 + 4000))
            best = None
            for _ in range(14):
                mid = (lo + hi) // 2
                content, templated, toks = measure(mid, args.code)
                n = len(toks)
                if n <= args.target_tokens:
                    best = (content, templated, toks, mid)
                    lo = mid + 1
                else:
                    hi = mid - 1
                if hi < lo:
                    break
            if best is None:
                raise RuntimeError('could not construct prompt below target')
            content, templated, toks, chars = best
            n = len(toks)
            if n < args.target_tokens * 0.90:
                raise RuntimeError(f'prompt construction undershot: {n} < {args.target_tokens}')
            needle_char = content.find(f'The secret code is {args.code}.')
            needle_templated_char = templated.find(f'The secret code is {args.code}')
            if needle_char < 0 or needle_templated_char < 0:
                raise RuntimeError('needle disappeared during prompt templating')
            prefix_tokens = len(post(url, '/tokenize', {'content': templated[:needle_templated_char],
                                                          'add_special': False, 'parse_special': True}, timeout=180)['tokens'])
            result.update({'prompt_tokens': n, 'content_chars': chars,
                           'needle_approx_token_fraction': prefix_tokens / max(1, n),
                           'needle_char_offset': needle_char})
            (out / 'prompt.txt').write_text(templated)
            (out / 'content.txt').write_text(content)
            print(f"PROMPT tokens={n} needle~{result['needle_approx_token_fraction']:.4f} chars={chars}", flush=True)
            t0 = time.monotonic()
            try:
                response = post(url, '/v1/chat/completions', {
                    'model': 'nemochonk', 'messages': messages(content),
                    'temperature': 0.0, 'seed': 42, 'max_tokens': args.max_tokens,
                    'cache_prompt': False,
                }, timeout=args.request_timeout)
            except urllib.error.HTTPError as e:
                result['http_error'] = e.code
                result['error_body'] = e.read().decode(errors='replace')
                raise
            elapsed = time.monotonic() - t0
            (out / 'response.json').write_text(json.dumps(response, indent=2) + '\n')
            msg = response['choices'][0]['message']
            final_content = msg.get('content') or ''
            text = final_content + '\n' + (msg.get('reasoning_content') or '')
            timings = response.get('timings', {})
            result.update({'elapsed_s': round(elapsed, 3), 'needle_found': args.code in text,
                           'needle_in_final_content': args.code in final_content,
                           'final_content': final_content[:2000],
                           'answer': text[:2000], 'timings': timings,
                           'tokens_evaluated': timings.get('tokens_evaluated'),
                           'tokens_predicted': timings.get('predicted_n'),
                           'prompt_per_second': timings.get('prompt_per_second'),
                           'predicted_per_second': timings.get('predicted_per_second')})
            print(f"RESULT found={result['needle_found']} final={result['needle_in_final_content']} elapsed={elapsed:.2f}s "
                  f"pp={result['prompt_per_second']} tg={result['predicted_per_second']} "
                  f"evaluated={result['tokens_evaluated']} answer={text[:120]!r}", flush=True)
    except Exception as e:
        result['error'] = repr(e)
        print(f'ERROR {args.name}: {e!r}', flush=True)
    finally:
        stop.set()
        if proc is not None:
            try:
                result['io_end'] = io_read_bytes(proc.pid)
                if 'io_after_load' in result:
                    result['post_load_read_bytes'] = result['io_end'] - result['io_after_load']
            except (FileNotFoundError, ProcessLookupError):
                pass
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try: proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill(); proc.wait(timeout=5)
        result['peak_vram_mib'] = peak[0]
        result['min_ram_mib'] = minimum[0]
        result['ram_floor_6144_pass'] = minimum[0] >= 6144
        result['avail_end_mib'] = avail_mib()
        result['gpu_end_mib'] = gpu_mib()
        cg = Path('/sys/fs/cgroup') / Path('/proc/self/cgroup').read_text().split('0::')[-1].strip().lstrip('/')
        sp = cg / 'memory.swap.peak'
        result['swap_peak'] = sp.read_text().strip() if sp.exists() else 'n/a'
        (out / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
        print('SUMMARY ' + json.dumps(result), flush=True)
    if not result.get('needle_in_final_content'):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
