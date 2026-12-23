"""Needles, follow-up turn, long decode, tool call and cancel through the real Strata server.  longctx.py CONFIG|llama TARGET_TOKENS"""
import json,subprocess,sys,time,urllib.request,pathlib,os
R=pathlib.Path(__file__).resolve().parents[3];C=R/"vendor/strata-glimmer/control-0.1.90";cfg,target=sys.argv[1],int(sys.argv[2]);U="http://127.0.0.1:8098"
log=open(f"/mnt/dev/kld-tmp/glimmer/server-{target}.log","w")
M=str(pathlib.Path.home()/"models/ISTA-DASLab/Muse-Glimmer-1.5-30B-GSQ-RCO-GGUF/Muse-Glimmer-1.5-30B-GSQ-RCO-IQ3_XXS.gguf")
cmd=[str(R/"vendor/llama.cpp-master/build/bin/llama-server"),"-m",M,"--jinja","-c",os.environ.get("CTX","65536"),"-np","1","-ngl","99","--fit","off","-ctk",os.environ.get("KV","f16"),"-ctv",os.environ.get("KV","f16"),"-fa","on","-t","10","-tb","12","-b","2048","-ub","512"] if cfg=="llama" else [str(C/"python/bin/python3.12"),str(C/"serve/server.py"),"--engine","strata","--config",cfg,"--fit-max-tokens"]
p=subprocess.Popen(["taskset","-c","0-11",*cmd,"--host","127.0.0.1","--port","8098"],stdout=log,stderr=log)
gpu=lambda:subprocess.getoutput("nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits")
def chat(msgs,n,timeout=420,**k):
    t=time.time();b={"model":"muse-glimmer-1.5-30b","messages":msgs,"max_tokens":n,"temperature":0,"reasoning_effort":"low","stream":True,"stream_options":{"include_usage":True},**k}
    r=urllib.request.urlopen(urllib.request.Request(U+"/v1/chat/completions",json.dumps(b).encode(),{"Content-Type":"application/json"}),timeout=timeout)
    first=None;txt="";think="";calls=[];u={}
    for l in r:
        if not l.startswith(b"data: ") or b"[DONE]" in l: continue
        d=json.loads(l[6:]);u=d.get("usage") or u
        for c in d.get("choices",[]):
            x=c["delta"]
            if any(x.get(q) for q in("content","reasoning_content","tool_calls")): first=first or time.time()
            txt+=x.get("content") or "";think+=x.get("reasoning_content") or "";calls+=x.get("tool_calls") or []
    e=time.time();first=first or e;o=u.get("completion_tokens",0)
    print(f"  prompt={u.get('prompt_tokens')} cached={(u.get('prompt_tokens_details') or {}).get('cached_tokens')} out={o} ttft={first-t:.1f}s decode={o/max(e-first,.01):.1f}t/s vram={gpu()}",flush=True)
    return txt,think,calls
try:
    t=time.time()
    while True:
        if p.poll() is not None: sys.exit("server exited: "+subprocess.getoutput(f"tail -15 {log.name}"))
        try: urllib.request.urlopen(U+"/health",timeout=2);break
        except Exception:
            if time.time()-t>120: sys.exit("not ready")
            time.sleep(1)
    print(f"ready in {time.time()-t:.0f}s vram={gpu()}")
    T,_,_=chat([{"role":"user","content":"What is 17*23? Answer with the number only."}],200);print("math:",T.strip()[:60])
    _,_,c=chat([{"role":"user","content":"What's the weather in Oslo? Use the tool."}],300,tools=[{"type":"function","function":{"name":"get_weather","parameters":{"type":"object","properties":{"city":{"type":"string"}},"required":["city"]}}}]);print("tool:",json.dumps(c)[:260])
    hay="\n".join(q.read_text(errors="ignore") for q in sorted((R/"docs").glob("*.md")))[:int(target*3.3)]
    N=[("harbor","48213"),("lantern","90577"),("orchard","31846")];L=len(hay)
    for (w,v),f in zip(reversed(N),(.9,.5,.08)): i=hay.index("\n",int(L*f));hay=hay[:i]+f"\nThe {w} access code is {v}.\n"+hay[i:]
    m=[{"role":"user","content":hay+"\n\nWhat are the harbor, lantern and orchard access codes? Reply with the three codes only."}]
    T,_,_=chat(m,400);print("needles:",T.strip()[:120],"PASS" if all(v in T for _,v in N) else "FAIL")
    m+=[{"role":"assistant","content":T},{"role":"user","content":"Now write a detailed 400-word summary of the main topics in the text above."}]
    T,_,_=chat(m,700);print("summary:",T.strip()[:300].replace("\n"," "))
    T,_,_=chat([{"role":"user","content":"Write a Python function that merges overlapping intervals."}],500);print("short after long:",T.strip()[:80].replace("\n"," "))
finally:
    p.terminate()
    try:p.wait(20)
    except Exception:p.kill()
    print(subprocess.getoutput(f"grep -aiE 'error|warn|spill|oom|out of memory|cpu_ffn|unknown' {log.name} | cut -c1-260 | tail -8"))
