import json,os,sys,hashlib,subprocess
from pathlib import Path
sys.path.insert(0,'logs/results/nemo-stop-gpu-20261229')
from stop_gpu import run_mode
assert os.environ.get('L3MS_HEAVY_SLOT_HELD') == '1'
out=Path(__file__).parent
cfg=json.loads(Path('vendor/strata-ncx-0244/strata-nemochonk-iq3s-vision.json').read_text())
image=Path('logs/results/nemochonk-iq3s-vision-20261224/dashboard.png').resolve()
for name in sys.argv[1:]:
    exe=cfg['exe'] if name=='control' else str(out/'ncx')
    if name!='control':
        os.environ['NCX_VISION_RETRY']='1'
    avail=int(subprocess.check_output(['free','-m']).splitlines()[1].split()[6])
    assert avail>=43000,avail
    print(name,avail,hashlib.sha256(Path(exe).read_bytes()).hexdigest(),flush=True)
    try:
        res=run_mode(name,'cpu' if name=='borrowed' else 'gpu',cfg,exe,image,out)
    except RuntimeError as exc:
        if 'out of memory' not in str(exc): raise
        res={'mode':name,'pass':False,'reason':str(exc)}
    print(json.dumps(res),flush=True)
    with (out/'results.jsonl').open('a') as f: print(json.dumps(res),file=f)
