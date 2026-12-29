"""Run from the serving checkout under gpu-slot.sh run --router-down."""
import json, os, runpy, shutil, subprocess, sys, tempfile, time
from pathlib import Path
import yaml

suite = runpy.run_path('bench-models/qwen4-quick-suite.py')
root = Path.cwd()
q = 'qwen4-35b-a3b'
g = 'gemma-4-26b-qat'
source = yaml.safe_load(Path.home().joinpath('services/l3ms/llama-swap.yaml').read_text())
url = 'http://127.0.0.1:18080'


def probe(model, prompt, n, temperature=0):
    r = suite['run_one'](url, model, prompt, n, temperature, .95, 20, 42)
    assert r['prompt_tokens'] and r['gen_s'] > 0 and r['completion_tokens'] > 1, r
    print(json.dumps(dict(arm=arm, model=model, **r)), flush=True)
    return r


def memory():
    available = int(subprocess.check_output(['free', '-m']).splitlines()[1].split()[6])
    if available < 12288:
        raise RuntimeError(available)


def setup(d):
    models = {}
    for name in (q, g, g+'-mtp'):
        spec = source['models'][name]
        if name == g and '--f16' in sys.argv:
            spec = source['models'][g+'-mtp'].copy()
            spec['cmd'] = '\n'.join(line for line in spec['cmd'].splitlines()
                                    if not line.strip().startswith('--spec-'))
        cmd = spec['cmd'].replace('0.0.0.0', '127.0.0.1')
        for key, value in source['macros'].items():
            cmd = cmd.replace('${'+key+'}', str(value))
        cmd = cmd.replace('${env.L3MS_ROOT}', str(root)).replace('--port 8089','--port 18089')
        if name == q:
            path = cmd.split('--config ')[1].split()[0]
            cfg = json.loads(Path(path).read_text())
            args = cfg['args']
            i = args.index('--expert-profile')+1
            shutil.copyfile(args[i], d/"seed.bin")
            args[i] = shutil.copyfile(args[i], str(d/'profile.bin'))
            cfg.update(log=str(d/'engine.log'), port=18089)
            (d/'q.json').write_text(json.dumps(cfg))
            cmd = cmd.replace(path, str(d/'q.json'))
        models[name] = dict(cmd=cmd, proxy='http://127.0.0.1:18089', env=spec.get('env', []))
    path = d/'swap.yaml'
    path.write_text(yaml.safe_dump(dict(healthCheckTimeout=300, models=models)))
    return str(path)


with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    config = setup(d)
    command = ['llama-swap','-config',config,'-listen','127.0.0.1:18080']
    if '--validate' in sys.argv:
        sys.exit(subprocess.call(command+['-validate']))
    assert os.environ.get('L3MS_HEAVY_SLOT_HELD') == '1'
    router = subprocess.Popen(command, stdout=sys.stderr)
    try:
        time.sleep(2)
        assert router.poll() is None
        prompts = suite['PROSE'][:3]+suite['CODE'][:3]
        if '--gemma' in sys.argv or '--f16' in sys.argv:
            images = 'logs/results/nemochonk-iq3s-vision-20261224'
            for arm, model in [('mtp1',g+'-mtp'), ('f16' if '--f16' in sys.argv else 'plain',g), ('mtp2',g+'-mtp')]:
                memory()
                probe(model,'Explain how clouds form in 100 words.',32)
                for p in prompts:
                    probe(model,p,384,.6)
                subprocess.run([sys.executable, '-I', images+'/probe.py', images, 'basic'],
                               stdout=sys.stderr, check=True)
            sys.exit(0)
        for arm, prior in [('restart',None), ('control1',g), ('warm1',g),
                           ('control2',g), ('warm2',g), ('control3',g), ('mtp',g+'-mtp')]:
            memory()
            if prior:
                probe(prior,'Explain how clouds form in 100 words.',32)
                for p in prompts:
                    probe(prior,p,384,.6)
                if arm == 'mtp':
                    break
            memory()
            shutil.copyfile(d/"seed.bin", d/"profile.bin")
            probe(q,'Explain how clouds form in 100 words.',32)
            if arm.startswith('warm'):
                probe(q,'Write a detailed history of English literature.',512)
            for p in prompts:
                probe(q,p,512)
            lines = (d/'engine.log').read_text(errors='replace').splitlines()
            for line in lines:
                if 'PCIe probe:' in line or 'experts cached' in line:
                    print(line[:180],file=sys.stderr)
    finally:
        router.terminate()
        router.wait(timeout=90)
