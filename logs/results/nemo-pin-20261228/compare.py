"""Compare all image embeddings and warm encoder latency against the original library."""
from pathlib import Path
import hashlib
import json
import sys
import numpy as np

root = Path(sys.argv[1])
for tag in ('stock','patch','patch2','stock2','resident','cpu','no-fa'):
    folder = Path(sys.argv[2]) if tag=='no-fa' and len(sys.argv)>2 else root
    times = np.loadtxt(folder/(tag+'.times'))
    for i,name in enumerate(('dashboard','chat','neon')):
        path = folder/f'{tag}-{i}.bin'
        ref = np.fromfile(root/f'stock-{i}.bin', np.float32)
        a = np.fromfile(path, np.float32)
        rows = times[times[:,0] == i]
        assert len(rows)==(1 if tag=='cpu' else 5)
        assert len(ref)==len(a)==int(rows[0,2])*3072
        assert np.isfinite(a).all()
        x,y = a.astype(float), ref.astype(float)
        cpu = np.fromfile(root/f'cpu-{i}.bin', np.float32).astype(float)
        print(json.dumps(dict(tag=tag, image=name, cpu_cosine=float((x@cpu)/(np.linalg.norm(x)*np.linalg.norm(cpu))), tokens=int(rows[0,2]),
              first_s=rows[0,3], warm_s=float(np.median(rows[1:,3])) if len(rows)>1 else None,
              max_abs=float(np.max(np.abs(a-ref))), cosine=float((x@y)/(np.linalg.norm(x)*np.linalg.norm(y))),
              sha256=hashlib.sha256(a.tobytes()).hexdigest())))
