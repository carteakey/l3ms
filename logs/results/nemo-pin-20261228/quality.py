"""Teacher-force the MXFP4 comparison on the frozen tokenizer input, including an F16 rerun."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import numpy as np

assert os.environ.get('L3MS_HEAVY_SLOT_HELD') == '1'
out = Path(sys.argv[1]).resolve()
out.mkdir(exist_ok=True)
scratch = Path(sys.argv[2]) if len(sys.argv)>2 else Path(tempfile.mkdtemp(prefix='nemo-accuracy-',dir=Path.home()/'.cache'))
print(scratch,file=sys.stderr)
ref = Path('/mnt/dev/kld-tmp/nemochonk/ref-nemo-f16.kld')
model = '/mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf'


def read(path):
    with path.open('rb') as f:
        assert f.read(8)==b'_logits_'
        n,v,c = map(int,np.fromfile(f,np.int32,3))
        ids = np.fromfile(f,np.int32,n*c).reshape(c,n)
        logits = np.memmap(path,np.uint16,'r',offset=f.tell(),shape=(c,n//2-1,4+v+(v%2)))
    return ids, logits.reshape(-1,logits.shape[-1]),v


ids, base, vocab = read(ref)
truth = ids[:,ids.shape[1]//2+1:].ravel()
assert len(truth)==4088


def unpack(row):
    scale,offset = row[:4].view(np.float32)
    return row[4:4+vocab].astype(np.float64)*scale+offset


for arm in ('floor','stock','base','split'):
    binary=Path('vendor/llama.cpp-chonk-v21/build/bin').resolve()
    raw=scratch/(arm+'.kld')
    env=dict(os.environ,LD_LIBRARY_PATH=str(binary),LLAMA_MOE_PIN_RESERVE_MIB='9444',
             LLAMA_MOE_CACHE_BORROW='0',LLAMA_MOE_CACHE_WARMUP='1',LLAMA_MOE_CACHE_DIRECT_IO='0',
             LLAMA_MOE_PREFILL_STREAM='1',LLAMA_MOE_PREFILL_STAGE_OVERLAP='1',LLAMA_CHONK_GRAPH_CACHE='0',
             LLAMA_NEMOCHONK_GDP3='compact',LLAMA_CHONK_MOE_PREFETCH='1',LLAMA_NEMOCHONK_MOE_PREFETCH='1',
             LLAMA_MOE_CACHE_FILL_CTAS='4',LLAMA_MOE_CACHE_MAX_IN_GRAPH='8',LLAMA_MOE_CACHE_STATS='1')
    if arm=='split':
        env.update(LLAMA_CHONK_CPU_COLD_MISS='1',LLAMA_CHONK_CPU_COLD_THREADS='4',LLAMA_CHONK_CPU_COLD_PIN='0',
                   LLAMA_CHONK_CPU_COLD_ALLOW_APPROX='1',LLAMA_CHONK_CPU_COLD_MAX_PER_LAYER='10',
                   LLAMA_CHONK_CPU_COLD_MAX_ROWS='1',LLAMA_CHONK_CPU_COLD_MAX_CRF='1000',CHONK_DUAL_PIPE_CPU_FRAC='0.5')
    kv='f16' if arm=='floor' else 'q8_0'
    cmd=[str(binary/'llama-perplexity'),'-m',model,'-f','logs/results/qwen4-kld-20261209/corpus.txt',
         '-ngl','99','--fit','off','-fa','on','-ctk',kv,'-ctv',kv,'--cpu-moe','-ot',r'token_embd\.weight=CPU',
         '--moe-cache-mib','3743' if arm=='stock' else '2719','--moe-cache-cpu-share','0.00','-c','1024','-b','1024','-ub','1',
         '-t','10','-tb','16','--load-mode','auto','--kl-divergence-base',str(raw),'--chunks','8']
    pins=out/(arm+'.pins')
    if not raw.exists():
        avail=int(subprocess.check_output(["free","-m"]).splitlines()[1].split()[6])
        print(arm,avail,file=sys.stderr,flush=True)
        assert avail>=55640
        with (out/(arm+'.log')).open('x') as log:
            with subprocess.Popen(cmd,env=env,stdout=log,stderr=log) as proc:
                # Perplexity suppresses model initialization logs. Check mappings after warmup.
                while proc.poll() is None:
                    if raw.exists() and raw.stat().st_size > 65536:
                        sizes=Path(f'/proc/{proc.pid}/smaps').read_text().splitlines()
                        count=sum(line.split()[1]=='1671168' for line in sizes if line.startswith('Size:'))
                        pins.write_text(str(count)+'\n')
                        break
                    try:
                        proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        pass
                if proc.wait():
                    raise RuntimeError(arm)
    assert int(pins.read_text())==28 and raw.stat().st_size==ref.stat().st_size
    tokens, logits, v = read(raw)
    assert np.array_equal(ids,tokens) and v==vocab and logits.shape==base.shape
    kl=[]
    for x,y in zip(base,logits):
        keep=x[4:4+v]!=0
        p=unpack(x)[keep]
        q=unpack(y)[keep]
        kl.append(float(np.dot(np.exp(p),p-q)))
    top=logits[:,4:4+v].argmax(axis=1)
    initial=base[:,4:4+v].argmax(axis=1)
    if arm=="floor":
        floor=float((top==initial).mean())
    print(json.dumps(dict(profile="nemochonk-95b-a7b-vision" if arm=="stock" else "",date="2026-12-28",reference="MXFP4 llama.cpp F16 KV",floor=floor,label=arm,positions=len(top),top1_agree=float((top==initial).mean()),
          accuracy=float((top==truth).mean()),ref_accuracy=float((initial==truth).mean()),
          kld_clipped=float(np.mean(kl)))),flush=True)
