#!/usr/bin/env python3
import json, re, sys
from pathlib import Path

WORK = Path('<L3MS_ROOT>/.local/nemochonk-recovery/context-128k-20261221')
pat = re.compile(r'\|\s*- CUDA0.*?\|\s*\d+\s*=\s*(\d+)\s*\+\s*\(\s*(\d+)\s*=\s*(\d+)\s*\+\s*(\d+)\s*\+\s*(\d+)\)')
namepat = re.compile(r'ctx(\d+)_b(\d+)_ub(\d+)_moe(\d+)\.log$')
rows = []
for arg in sys.argv[1:]:
    for log in Path(arg).rglob('*.log'):
        mname = namepat.search(log.name)
        if not mname:
            continue
        text = log.read_text(errors='replace')
        m = pat.search(text)
        if not m:
            continue
        free, total, model, context, compute = map(int, m.groups())
        ctx, batch, ub, moe = map(int, mname.groups())
        candidate = 'candidate' in str(log.parent)
        rows.append({
            'ts': '2026-12-21T16:47:14Z', 'kind': 'fit_projection',
            'binary': ('.local/nemochonk-recovery/context-128k-20261221/megachonk-sparse/build/bin/llama-server'
                       if candidate else 'vendor/llama.cpp-chonk/build/bin/llama-server'),
            'patch': 'PR35176' if candidate else 'none',
            'run': str(log.parent), 'ctx': ctx, 'batch': batch, 'ubatch': ub,
            'moe_cache_mib': moe, 'model_mib': model, 'context_mib': context,
            'compute_mib': compute, 'projected_mib': total, 'free_mib': free,
            'margin_mib': free - total,
            'verdict': 'reject_fit' if total > free else 'projection_only',
            'log': str(log),
        })
for row in sorted(rows, key=lambda r: (r['binary'], r['moe_cache_mib'], -r['ubatch'])):
    print(json.dumps(row, separators=(',', ':')))
