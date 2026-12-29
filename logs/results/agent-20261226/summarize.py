"""Prepare timing records without answer text or unreliable single-chunk throughput."""
import json
from pathlib import Path
import re
from statistics import median

folder=Path(__file__).resolve().parent
rows=[]
for group in ('ncx','hybrid','q4','repeat','stress'):
    if not (folder/(group+'.jsonl')).exists():
        continue
    for line in (folder/(group+'.jsonl')).read_text().splitlines():
        r=json.loads(line)
        arm=folder/group/r['tag']
        r.pop('answer',None)
        r.pop('start',None)
        if not r.get('tps') or r['ct']<32 or not r['label'].startswith(('decode','after','image')):
            r.pop('tps',None)
        r['group']=group
        log=arm/'engine.log'
        if log.exists():
            m=re.search(r'(?:host link |PCIe probe: )([\d.]+) GB/s',log.read_text())
            r['link']=float(m[1]) if m else None
        else:
            s=(arm/'server.log').read_text(errors='replace')
            assert 'pinning 20/28' in s
            r['cpu_split']=float(re.search(r'cpu-split=([\d.]+)',s)[1])
        r['free_mib_min']=min(map(int,(arm/'vram.txt').read_text().split()))
        rows.append(r)

def stats(group,tag,label):
    selected=[r for r in rows if r['group']==group and r['tag'].startswith(tag) and r['label'].startswith(label)]
    if selected:
        print(group,tag,label,len(selected),'ok',sum(r['ok'] for r in selected),
              {k:round(median(r[k] for r in selected),3) for k in ('ttft','wall','tps') if k in selected[0]})

for tag in ('one','two','daily'):
    for label in ('long','short'):
        stats('ncx' if tag=='daily' else 'repeat',tag,label)
for tag in ('mxbase','mxsplit'):
    for label in ('image','after'):
        stats('hybrid',tag,label)
for tag in ('qcold','qswap','qprime'):
    for label in ('load','decode'):
        stats('repeat' if tag=='qprime' else 'q4',tag,label)
for r in rows:
    if r['group']=='stress' or not r['ok']:
        print(r)
with (folder/'measurements.jsonl').open('w') as out:
    for r in rows:
        print(json.dumps(r),file=out)
