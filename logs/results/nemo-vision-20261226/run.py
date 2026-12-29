"""Use from L3MS root under gpu-slot.sh run --router-down."""
import base64, json, os, subprocess, sys, time, urllib.request
from pathlib import Path
import yaml

root = Path.cwd()
out = Path(sys.argv[1]).resolve()
out.mkdir(parents=True, exist_ok=False)
src = yaml.safe_load((Path.home()/'services/l3ms/llama-swap.yaml').read_text())
assets = Path('logs/results/nemochonk-iq3s-vision-20261224')
filler = Path('logs/results/nemochonk-iq3s-strata-20261224/prompt.txt').read_text()
pic = base64.b64encode((assets/'dashboard.png').read_bytes()).decode()
url = 'http://127.0.0.1:18080/v1/chat/completions'


def request(tag, label, prefix, images=1):
    question = 'Which job failed, how long did it take and what does the error say? Give the job name and all numbers.'
    msg = [dict(type='text',text=prefix+'\nIgnore the text above. Read the screenshot. '+question)]
    msg += [dict(type='image_url',image_url=dict(url='data:image/png;base64,'+pic))]*images
    if images==3:
        for idx, name in enumerate(['chat','jobs-ops'],1):
            encoded=base64.b64encode(Path(f'docs/screenshots/l3ms-{name}.png').read_bytes()).decode()
            msg[idx+1]=dict(type='image_url',image_url=dict(url='data:image/png;base64,'+encoded))
        msg.append(dict(type='text',text='Answer only for the first picture, the CI dashboard. '+question))
    data = dict(model=tag, messages=[dict(role='user',content=msg)], temperature=0, max_tokens=600)
    start = time.monotonic()
    with urllib.request.urlopen(urllib.request.Request(url,json.dumps(data).encode(),{'Content-Type':'application/json'}),timeout=420) as res:
        result=json.load(res)
    elapsed=round(time.monotonic()-start,3)
    ans=result['choices'][0]['message'].get('content') or ''
    ok=all(x in ans.lower() for x in ['unit-tests','94','418','503'])
    row=dict(tag=tag,label=label,ok=ok,seconds=elapsed,usage=result['usage'],answer=ans[:400])
    print(json.dumps(row),flush=True)
    if images==3 and row['usage']['prompt_tokens'] < 72628:
        raise RuntimeError('Insufficient context')
    if not ok:
        raise RuntimeError(row)


def setup(tag, folder):
    mx = tag.startswith('mx')
    name = 'nemochonk-95b-a7b-vision' if mx else 'nemochonk-95b-a7b-iq3s-vision'
    cmd = src['models'][name]['cmd']
    for k,v in src['macros'].items():
        cmd=cmd.replace('${'+k+'}',str(v))
    cmd=cmd.replace('${env.L3MS_ROOT}',str(root)).replace('0.0.0.0','127.0.0.1').replace('--port 8089','--port 18089')
    env=[]
    if mx:
        env=['NEMOCHONK_FORCE_PIN_LAYERS=21','L3MS_ROOT='+str(root)]
        if 'gpu' in tag:
            cmd=cmd.replace('--no-mmproj-offload','--mmproj-on-demand')
        if 'stock' not in tag:
            cmd=cmd.replace('-fitt 512','-fitt 1536' if 'wide' in tag else '-fitt 1024')
    else:
        path=cmd.split('--config ')[1].split()[0]
        cfg=json.loads(Path(path).read_text())
        if 'live' not in tag:
            for k in ('exe','cwd'):
                cfg[k]=cfg[k].replace('strata-ncx-0244','strata-ncx-11861')
            cfg['env']['NCX_IMG_SUPER']='1' if 'super' in tag else '0'
        cfg.update(log=str(folder/'engine.log'),port=18089)
        (folder/'config.json').write_text(json.dumps(cfg, indent=2))
        cmd=cmd.replace(path,str(folder/'config.json'))
    return dict(cmd=cmd,env=env,proxy='http://127.0.0.1:18089')


def run(tag):
    folder=out/tag
    folder.mkdir()
    cfg=folder/'swap.yaml'
    cfg.write_text(yaml.safe_dump(dict(healthCheckTimeout=300,logToStdout='both',models={tag:setup(tag,folder)})))
    subprocess.run(['llama-swap','-config',str(cfg),'-validate'],check=True,stdout=sys.stderr)
    if '--validate' in sys.argv:
        return
    if os.getenv('L3MS_HEAVY_SLOT_HELD')!='1':
        raise RuntimeError('GPU slot required')
    avail=int(subprocess.check_output(['free','-m']).splitlines()[1].split()[6])
    if avail < (21*1632+12288+3300 if tag.startswith('mx') else 12288):
        raise RuntimeError(('RAM gate',avail))
    print(tag,'free MiB',avail,file=sys.stderr,flush=True)
    with (folder/'router.log').open('w') as log,(folder/'vram.txt').open('w') as v:
        smi=subprocess.Popen(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits','-lms','200'],stdout=v)
        router=subprocess.Popen(['llama-swap','-config',str(cfg),'-listen','127.0.0.1:18080'],stdout=log,stderr=log)
        try:
            time.sleep(2)
            assert router.poll() is None
            body=dict(model=tag,messages=[dict(role='user',content='Count to ten')],max_tokens=64)
            with urllib.request.urlopen(urllib.request.Request(url,json.dumps(body).encode(),{'Content-Type':'application/json'}),timeout=350) as r:
                assert json.load(r)['usage']['completion_tokens']>0
            if 'stress' in tag:
                request(tag,'three',filler+filler[:40000],3)
                request(tag,'recovery','After three images.')
                return
            if tag.startswith('mx'):
                for i in range(3):
                    request(tag,'screen'+str(i),str(i))
            else:
                for i,n in enumerate([30000,60000,185000]):
                    request(tag,'long'+str(i),str(i)+' '+filler[:n])
                request(tag,'follow','Short check.')
            subprocess.run([sys.executable,'-I',str(assets/'probe.py'),str(assets),'tools'],check=True,timeout=600,stdout=log,stderr=log)
        finally:
            router.terminate()
            router.wait(timeout=100)
            smi.terminate()
            smi.wait()
            time.sleep(4)
            print(tag,'min free VRAM',min(map(int,(folder/'vram.txt').read_text().split())),file=sys.stderr)

for arm in sys.argv[2:]:
    if not arm.startswith('--'):
        run(arm)
