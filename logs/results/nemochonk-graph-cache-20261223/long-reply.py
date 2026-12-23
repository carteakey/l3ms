import subprocess,json,time,threading,urllib.request,sys
env=subprocess.run(['systemctl','--user','show','llama-swap.service','-p','Environment','--value'],capture_output=True,text=True).stdout.split()
key=next(x.split('=',1)[1] for x in env if x.startswith('LLAMA_SWAP_API_KEY='))
B='http://127.0.0.1:8080'
def req(path,data=None,method=None):
    return urllib.request.Request(B+path,data=json.dumps(data).encode() if data is not None else None,method=method,headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
print('unload',urllib.request.urlopen(req('/api/models/unload',{},'POST'),timeout=60).status,flush=True)
time.sleep(3)
free=lambda:int(subprocess.run(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits'],capture_output=True,text=True).stdout)
N=int(sys.argv[1]); n=0; low=False; t0=time.time(); first=None; nextp=0; lo=99999; last={}
body={'model':'nemochonk-95b-a7b','stream':True,'max_tokens':N,'ignore_eos':True,'temperature':0.7,'timings_per_token':True,
 'messages':[{'role':'user','content':'Write a very long, detailed technical handbook on building a small home server, chapter by chapter, with configuration examples and code. Keep going, never summarise.'}]}
with urllib.request.urlopen(req('/v1/chat/completions',body),timeout=400) as r:
    for l in r:
        if not l.startswith(b'data: {'): continue
        d=json.loads(l[6:])
        if 'timings' in d: last=d['timings']
        n=last.get('predicted_n',n)
        if first is None and n: first=time.time(); print('first token after %.0fs'%(first-t0),flush=True)
        if first and time.time()>=nextp:
            nextp=time.time()+5; f=free(); lo=min(lo,f)
            print('%4.0fs n=%d free=%d MiB tg=%.1f'%(time.time()-first,n,f,last.get('predicted_per_second',0)),flush=True)
            if f<70: print('STOPPED: memory low',flush=True); break
print('END n=%d lowest_free=%d final=%s'%(n,lo,json.dumps(last)))
