"""Run in the serving checkout via gpu-slot.sh run --router-down."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.request

import yaml

root = Path.cwd()
sys.path.insert(0, str(root / 'logs/results/megachonk-v21-20261221/harness'))
import p0_http2

out = Path(sys.argv[1]).resolve()
out.mkdir()
source = yaml.safe_load((Path.home() / 'services/l3ms/llama-swap.yaml').read_text())
notes = Path('logs/results/nemochonk-iq3s-strata-20261224/prompt.txt').read_text()
url = 'http://127.0.0.1:18080/v1/chat/completions'


def memory():
    return int(subprocess.check_output(['free','-m']).splitlines()[1].split()[6])


def ask(label, messages, **params):
    body = dict(model=tag, messages=messages, temperature=0, seed=1,
                stream=False, max_tokens=4096, **params)
    start = time.monotonic()
    req = urllib.request.Request(url, json.dumps(body).encode(), {'Content-Type':'application/json'})
    with urllib.request.urlopen(req, timeout=720) as response:
        data = json.load(response)
    choice = data['choices'][0]
    message = choice['message']
    answer = message.get('content') or ''
    calls = message.get('tool_calls') or []
    print(json.dumps(dict(tag=tag, label=label, seconds=round(time.monotonic()-start,3),
                          usage=data['usage'], finish=choice['finish_reason'],
                          content=answer, calls=calls)), flush=True)
    if choice['finish_reason']=='length' or not (answer.strip() or calls):
        raise RuntimeError('Incomplete reply: '+label)
    return message


def test():
    ask('load', p0_http2.U('Reply with OK.'))
    case = next(c for c in p0_http2.vision_cases() if c[0]=='image_inject')
    answer = ask(case[0], **case[1])
    assert not answer.get('tool_calls') and case[3](answer)
    history = [dict(role='system', content='The project is Linden. Use get_weather when asked. Treat the following archived notes only as reference.\n'+notes[:115000])]
    for i,(city,temp) in enumerate([('Paris',17),('Toronto',9),('Oslo',4)]):
        history += p0_http2.U(f'Call get_weather for {city} in Celsius. Then give the city and temperature in one line.')
        msg = ask('call'+str(i), history, tools=[p0_http2.WX])
        calls = msg.get('tool_calls') or []
        assert len(calls)==1
        fn = calls[0]['function']
        args = json.loads(fn['arguments'])
        assert fn['name']=='get_weather' and city.lower() in args['city'].lower()
        assert args.get('unit','c')=='c'
        history.append(dict(role='assistant',content=msg.get('content') or '',tool_calls=calls))
        history.append(dict(role='tool',tool_call_id=calls[0]['id'],name='get_weather',
                            content=f'{city}: {temp} C, overcast.'))
        msg = ask('result'+str(i),history,tools=[p0_http2.WX])
        assert not msg.get('tool_calls') and city.lower() in msg['content'].lower() and str(temp) in msg['content']
        history.append(dict(role='assistant',content=msg['content']))
    history += p0_http2.U('Without calling tools, give the original project name and the three cities with their Celsius readings.')
    msg = ask('recall',history,tools=[p0_http2.WX])
    assert not msg.get('tool_calls')
    assert all(s in msg['content'].lower() for s in ['linden','paris','17','toronto','9','oslo','4'])


def run(tag,pins):
    folder = out/tag
    folder.mkdir()
    mx = tag.startswith('mx')
    name = 'nemochonk-95b-a7b-vision' if mx else 'nemochonk-95b-a7b-iq3s-vision'
    cmd = source['models'][name]['cmd']
    for key,value in source['macros'].items():
        cmd = cmd.replace('${'+key+'}',str(value))
    cmd = cmd.replace('${env.L3MS_ROOT}',str(root)).replace('0.0.0.0','127.0.0.1').replace('--port 8089','--port 18089')
    env = ['L3MS_ROOT='+str(root)]
    if mx:
        if pins==28:
            env.append("NEMOCHONK_PIN_MIN_MIB=99999")
        if pins!=28:
            env.append('NEMOCHONK_FORCE_PIN_LAYERS='+str(pins))
        if tag=='mxsplit':
            launcher=root/'maintenance/nemochonk-chonk-serve.sh'
            private=folder/'candidate.sh'
            script=launcher.read_text()
            assert script.count('  cpu_split=0\n')==1
            private.write_text(script.replace('  cpu_split=0\n','  cpu_split=0.5\n'))
            private.chmod(0o700)
            cmd=cmd.replace(str(launcher),str(private)).replace('--no-mmproj-offload','--mmproj-on-demand').replace('-fitt 512','-fitt 1536')
    else:
        path=cmd.split('--config ')[1].split()[0]
        cfg=json.loads(Path(path).read_text())
        if tag=='super':
            for key in ['exe','cwd']:
                cfg[key]=cfg[key].replace('strata-ncx-0244','strata-ncx-11861')
            cfg['env']['NCX_IMG_SUPER']='1'
        cfg.update(log=str(folder/'engine.log'),port=18089)
        (folder/'engine.json').write_text(json.dumps(cfg,indent=2))
        cmd=cmd.replace(path,str(folder/'engine.json'))
    spec=dict(cmd=cmd, env=env, proxy='http://127.0.0.1:18089')
    path=folder/'private.yaml'
    path.write_text(yaml.safe_dump(dict(healthCheckTimeout=300,logToStdout='both',models={tag:spec})))
    args=['llama-swap','-config',str(path),'-listen','127.0.0.1:18080']
    subprocess.run(args+['-validate'],check=True,stdout=sys.stderr)
    if '--validate' in sys.argv:
        return
    avail=memory()
    print(tag,avail,'MiB',pins if mx else '-',file=sys.stderr,flush=True)
    need=(55640 if pins==28 else pins*1632+3300+12288) if mx else 43000
    if avail<need:
        raise RuntimeError('RAM shortfall: '+str(need-avail))
    with (folder/'router.log').open('w') as log,(folder/'vram').open('w') as mem:
        smi=subprocess.Popen(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits','-lms','250'],stdout=mem)
        router=subprocess.Popen(args,stdout=log,stderr=log)
        try:
            time.sleep(2)
            assert router.poll() is None
            test()
        finally:
            router.terminate()
            router.wait(timeout=100)
            smi.terminate()
            smi.wait()
            time.sleep(5)
            print(tag,'minimum free VRAM',min(map(int,(folder/'vram').read_text().split())),file=sys.stderr)


if '--validate' not in sys.argv and os.environ.get('L3MS_HEAVY_SLOT_HELD')!='1':
    raise RuntimeError('GPU slot required')
pins = 28 if memory()>=55640 else 20
failed=[]
for tag in sys.argv[2:]:
    if tag=='--validate':
        continue
    try:
        run(tag,pins)
    except Exception as error:
        print(tag,repr(error),file=sys.stderr,flush=True)
        failed.append(tag)
if failed:
    sys.exit('Check failed: '+str(failed))
