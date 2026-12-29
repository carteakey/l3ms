"""Test cancellation between images and during image prefill on the engine's stdio protocol."""
import json, os, subprocess, sys, time
from pathlib import Path

assert os.environ['L3MS_HEAVY_SLOT_HELD']=='1'
cfg=json.loads(Path(sys.argv[1]).read_text())
image=Path('logs/results/nemochonk-iq3s-vision-20261224/dashboard.png').resolve()
args=[cfg['exe'],'--serve',*cfg['args'],'--vision',cfg['nemochonk_vision'],'--vision-mode','cpu','--ram-gib','33.16','--vram-gib','11.64']
engine=subprocess.Popen(args, stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,
                        env={**os.environ,**cfg['env'],'NCX_IMG_CACHE_MIB':'0'})

def send(s):
    print(s,file=engine.stdin,flush=True)

def read(end):
    tokens=[]
    for line in engine.stdout:
        if line.startswith('ERR'):
            raise RuntimeError(line)
        if line.startswith('T '):
            tokens.append(int(line.split()[1]))
        if line.startswith(end):
            print(line.strip(),tokens,flush=True)
            return tokens,line
    raise RuntimeError('engine exited')

try:
    read('READY')
    def check():
        send('GEN 8 temperature=0 1,1000,2000,3000,4000')
        tokens,_=read('DONE')
        assert tokens
        return tokens
    ref=check()
    for images, delay in [(3,.35),(1,4.0)]:
        ids=[1,245]+[10]*(1196*images)+[1234,2345,3456]*7000
        start=time.monotonic()
        send('GEN 8 temperature=0 '+('image='+str(image)+' ')*images+','.join(map(str,ids)))
        time.sleep(delay)
        send('STOP')
        _,line=read('DONE')
        print('images',images,'STOP after',delay,'elapsed',round(time.monotonic()-start,3),flush=True)
        assert 'stopped' in line and check()==ref
finally:
    if engine.poll() is None:
        send('QUIT')
        engine.wait(timeout=60)
