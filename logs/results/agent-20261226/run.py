"""Run from the serving checkout with a new results directory and a private router."""
import base64
import concurrent.futures
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import time
import urllib.request

import yaml

root = Path.cwd()
out = Path(sys.argv[1]).resolve()
out.mkdir()
source = yaml.safe_load((Path.home() / 'services/l3ms/llama-swap.yaml').read_text())
suite = runpy.run_path('bench-models/qwen4-quick-suite.py')
text = Path('logs/results/nemochonk-iq3s-strata-20261224/prompt.txt').read_text()
picture = base64.b64encode(Path('logs/results/nemochonk-iq3s-vision-20261224/dashboard.png').read_bytes()).decode()
names = {'daily':'nemochonk-95b-a7b-iq3s-vision', 'batch':'nemochonk-95b-a7b-iq3s',
         'mx':'nemochonk-95b-a7b-vision','q':'qwen4-35b-a3b','gem':'gemma-4-26b-qat'}
url = 'http://127.0.0.1:18080/v1/chat/completions'


def model(kind, tag, folder):
    cmd = source['models'][names[kind]]['cmd']
    for k,v in source['macros'].items():
        cmd = cmd.replace('${'+k+'}', str(v))
    cmd = cmd.replace('${env.L3MS_ROOT}',str(root)).replace('0.0.0.0','127.0.0.1').replace('--port 8089','--port 18089')
    env = []
    if kind == 'mx':
        launcher = root/'maintenance/nemochonk-chonk-serve.sh'
        script = launcher.read_text()
        assert script.count('  cpu_split=0\n') == 1
        private = folder/'serve.sh'
        private.write_text(script.replace('  cpu_split=0\n','  cpu_split="${NEMOCHONK_CPU_SPLIT_VISION:-0}"\n'))
        private.chmod(0o700)
        split = '0.5' if 'split' in tag else '0'
        env = ['L3MS_ROOT='+str(root),'NEMOCHONK_FORCE_PIN_LAYERS=20','NEMOCHONK_CPU_SPLIT_VISION='+split]
        cmd = cmd.replace(str(launcher),str(private)).replace('--no-mmproj-offload','--mmproj-on-demand').replace('-fitt 512','-fitt 1536')
    elif kind != 'gem':
        path = cmd.split('--config ')[1].split()[0]
        cfg = json.loads(Path(path).read_text())
        if kind == 'q':
            i = cfg['args'].index('--expert-profile')+1
            cfg['args'][i] = shutil.copyfile(cfg['args'][i],str(folder/'profile.bin'))
        if kind == 'batch':
            engine = root/'vendor/strata-ncx-11742'
            cfg.update(exe=str(engine/'build-ada/strata-nemochonk'),cwd=str(engine/'build-ada'),
                       parallel=2 if 'two' in tag else 1, nemochonk_dmtp5='')
            cmd = cmd.replace(cmd.split()[4],str(engine/'terminal/serve/server.py'))
            cfg['args'] = cfg['args'][:6]+['--conversation-cache-mib','0','--spec','0']
        cfg.update(port=18089,log=str(folder/'engine.log'))
        (folder/'config.json').write_text(json.dumps(cfg,indent=2))
        cmd = cmd.replace(path,str(folder/'config.json'))
    return dict(cmd=cmd,env=env,proxy='http://127.0.0.1:18089')


def ask(label, content, limit=128, want=(), target=None):
    body = dict(model=target or tag, messages=content if isinstance(content,list) else [user(content)],
                temperature=0,seed=42,top_p=.95,top_k=20,max_tokens=limit,stream=True,
                stream_options={'include_usage':True},reasoning_effort='off',
                chat_template_kwargs={'enable_thinking':False})
    req = urllib.request.Request(url,json.dumps(body).encode(),{'Content-Type':'application/json'})
    start = time.monotonic()
    first = None
    reply = ''
    usage = {}
    with urllib.request.urlopen(req,timeout=480) as resp:
        for raw in resp:
            if not raw.startswith(b'data:') or b'[DONE]' in raw:
                continue
            data = json.loads(raw[5:])
            if data.get('error'):
                raise RuntimeError(data['error'])
            usage = data.get('usage') or usage
            delta = (data.get('choices') or [{}])[0].get('delta',{})
            if delta.get('content') or delta.get('reasoning_content'):
                first = first or time.monotonic()
                last = time.monotonic()
                reply += delta.get('content') or ''
    assert first and usage.get('completion_tokens'), (label,usage)
    row = dict(tag=tag,label=label,start=round(start,3),ttft=round(first-start,3),
               wall=round(time.monotonic()-start,3),pt=usage['prompt_tokens'],ct=usage['completion_tokens'],
               cached=(usage.get('prompt_tokens_details') or {}).get('cached_tokens'),
               tps=round((usage['completion_tokens']-1)/(last-first),2) if usage['completion_tokens'] >= 32 and last-first > .01 else None,
               ok=bool(reply.strip()) and all(x.lower() in reply.lower() for x in want))
    if want:
        row['answer']=reply[:130]
    print(json.dumps(row),flush=True)
    return reply


def user(x):
    return {'role':'user','content':x}


def prefix():
    for size,chars in [(32,115000),(64,229000),(128,450000)]:
        material = (text*3)[:chars]
        prompt = f'Agent notes {size}. The project name is Limebird.\n'+material+'\nThe build label is Goldfinch. Reply only with the project name and build label.'
        messages = [user(prompt)]
        ans = ask(f'cold{size}',messages,128,['Limebird','Goldfinch'])
        messages += [dict(role='assistant',content=ans),user('Return just the build label.')]
        ans = ask(f'warm{size}',messages,128,['Goldfinch'])
        ask(f'other{size}',f'Other client {size}. What is 17 times 23? Number only.',96,['391'])
        messages += [dict(role='assistant',content=ans),user('Return just the project name.')]
        ask(f'resume{size}',messages,128,['Limebird'])


def pair():
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        for i in range(3):
            prompt=f'Workspace {i}. The ticket is Violet-{132+i}.\n'+text[:115000]+'\nOutput only the ticket from the start.'
            long=pool.submit(ask,f'long{i}',prompt,128,[f'Violet-{132+i}'])
            time.sleep(1)
            short=pool.submit(ask,f'short{i}',f'Client {i}. What is 17 times 23? Number only.',64,['391'])
            long.result()
            short.result()


def run(tag):
    folder=out/tag
    folder.mkdir()
    kind=next((k for k in ('mx','daily','q') if tag.startswith(k)), 'batch')
    models={tag:model(kind,tag,folder)}
    if tag.startswith('qswap'):
        models['gem']=model('gem',tag,folder)
    cfg=folder/'swap.yaml'
    cfg.write_text(yaml.safe_dump(dict(healthCheckTimeout=300,logToStdout='both',models=models)))
    cmd=['llama-swap','-config',str(cfg),'-listen','127.0.0.1:18080']
    subprocess.run(cmd+['-validate'],check=True,stdout=sys.stderr)
    if '--validate' in sys.argv:
        return
    assert os.getenv('L3MS_HEAVY_SLOT_HELD')=='1'
    avail=int(subprocess.check_output(['free','-m']).splitlines()[1].split()[6])
    print(tag,avail,'MiB',file=sys.stderr,flush=True)
    if avail < {'mx':48228,'batch':43000,'daily':43000}.get(kind,12288):
        raise RuntimeError('RAM gate')
    with (folder/'server.log').open('w') as log,(folder/'vram.txt').open('w') as gpu:
        smi=subprocess.Popen(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits','-lms','250'],stdout=gpu)
        router=subprocess.Popen(cmd,stdout=log,stderr=log)
        try:
            time.sleep(2)
            assert router.poll() is None
            if 'gem' in models:
                ask('prior','Explain why it rains.',128,target='gem')
            if tag.startswith('qprime'):
                start = time.monotonic()
                subprocess.run([sys.executable, str(Path(__file__).with_name('prime.py'))], check=True)
                print(tag, 'prime seconds', round(time.monotonic()-start,3), file=sys.stderr, flush=True)
            ask('load','Explain why it rains.',64)
            if kind=='q':
                for i,p in enumerate(suite['PROSE'][:3]+suite['CODE'][:3]):
                    ask(f'decode{i}',p,512)
            if kind=='mx' and 'stress' in tag:
                parts=[dict(type='text',text=text+text[:40000])]
                for path in ('logs/results/nemochonk-iq3s-vision-20261224/dashboard.png',
                             'docs/screenshots/l3ms-chat.png','docs/screenshots/l3ms-jobs-ops.png'):
                    data=base64.b64encode(Path(path).read_bytes()).decode()
                    parts.append(dict(type='image_url',image_url=dict(url='data:image/png;base64,'+data)))
                parts.append(dict(type='text',text='Ignore the notes above. Which job failed in the first picture? Include duration and all error numbers.'))
                ask('stress',[user(parts)],600,['unit-tests','94','418','503'])
                ask('recovery','What is 17 times 23? Just the number.',96,['391'])
            elif kind=='mx':
                for i in range(6):
                    parts=[dict(type='text',text=f'Run {i}. Which job failed, how long did it take, and what does the error line say? Include all numbers.'),
                           dict(type='image_url',image_url=dict(url='data:image/png;base64,'+picture))]
                    ask(f'image{i}',[user(parts)],650,['unit-tests','94','418','503'])
                ask('after','Write a Python LRU cache class with unit tests.',600,['class'])
            if kind in ('batch','daily'):
                pair()
            if kind=='daily' or tag=='two1':
                prefix()
        finally:
            router.terminate()
            router.wait(timeout=120)
            smi.terminate()
            smi.wait()
            time.sleep(5)
            print(tag,'min free VRAM',min(map(int,(folder/'vram.txt').read_text().split())),file=sys.stderr,flush=True)


for tag in sys.argv[2:]:
    if not tag.startswith('--'):
        run(tag)
