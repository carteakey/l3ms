"""Muse Glimmer 1.5 30B: llama.cpp vs strata-glimmer on identical prompt ids, greedy.
usage: ab.py llama|strata   (router must already be stopped)"""
import json,os,subprocess,sys,time,urllib.request,pathlib,struct
H=pathlib.Path(__file__).resolve().parent;R=H.parents[2]
MD=pathlib.Path.home()/"models/ISTA-DASLab/Muse-Glimmer-1.5-30B-GSQ-RCO-GGUF"
M=str(MD/f"Muse-Glimmer-1.5-30B-GSQ-RCO-{os.environ.get('QUANT','IQ3_XXS')}.gguf");D=str(MD/"dflash-Muse-Glimmer-1.5-30B-Q4_K.gguf")
S=pathlib.Path(os.environ.get("SCRATCH","/tmp/claude-1000/s/730590596502/scratchpad"));U="http://127.0.0.1:8097"
GEN=256
KEYS=os.environ.get("KEYS","prose,code,edit,pp8k").split(",")
SRC=(R/"maintenance/check-serving-configs.py").read_text()
P={"prose":"Write a 250-word story about a lighthouse keeper who finds a letter.",
"code":"Write a Python LRU cache class with get, put, delete, TTL expiry and thread safety, with docstrings.",
"edit":"Rewrite this file with every function's first line given a trailing comment `# checked`. Output only the code.\n\n"+"\n".join(SRC.splitlines()[:90]),
"pp8k":"Summarize what this code does in detail.\n\n"+(SRC*3)[:32000]}
def vram(): return subprocess.getoutput("nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits")
def post(p,b): return json.load(urllib.request.urlopen(urllib.request.Request(U+p,json.dumps(b).encode(),{"Content-Type":"application/json"}),timeout=300))
def llama(name,extra,env={}):
    log=open(S/f"{name}.log","w")
    p=subprocess.Popen([str(R/"vendor/llama.cpp-master/build/bin/llama-server"),"-m",M,"-ngl","99","--fit","off","-np","1","-fa","on","--jinja","--host","127.0.0.1","--port","8097",*extra],stdout=log,stderr=log,env={**os.environ,**env})
    out={}
    try:
        for _ in range(90):
            if p.poll() is not None: print(name,"FAILED TO START",subprocess.getoutput(f"grep -iE 'error|memory|fail' {S}/{name}.log | tail -4"));return None
            try: urllib.request.urlopen(U+"/health");break
            except Exception: time.sleep(1)
        ids=json.load(open(S/"ids.json")) if (S/"ids.json").exists() else {}
        for k,t in P.items():
            if k not in ids:
                q=post("/apply-template",{"messages":[{"role":"user","content":t}],"reasoning_effort":"low"})["prompt"]
                ids[k]=post("/tokenize",{"content":q,"add_special":False,"parse_special":True})["tokens"]
            r=post("/completion",{"prompt":ids[k],"n_predict":GEN,"temperature":0,"cache_prompt":False,"return_tokens":True,"ignore_eos":True})
            t=r["timings"];out[k]=r["tokens"]
            print(f"{name:14} {k:6} prompt={t['prompt_n']:5} pp={t['prompt_per_second']:7.0f} tg={t['predicted_per_second']:6.1f} draft={t.get('draft_n_accepted',0)}/{t.get('draft_n',0)} vram={vram()}",flush=True)
        json.dump(ids,open(S/"ids.json","w"))
    except Exception as e: print(name,"ERROR",e,subprocess.getoutput(f"tail -3 {S}/{name}.log"))
    finally: p.terminate();p.wait()
    return out
def strata(name,extra):
    ids=json.load(open(S/"ids.json"));ref=json.load(open(S/"ref.json"))
    with open(S/"jobs.jsonl","w") as f:
        for k in KEYS: f.write(json.dumps({"id":k,"prompt_ids":ids[k],"cont_ids":ref[k],"tf":len(ref[k]) if name.endswith("s-plain") else 0,"gen":GEN})+"\n")
    exe=next((R/"vendor/strata-glimmer/engine-0.1.90").rglob("strata-glimmer"));od=S/name
    env={**os.environ,"LD_LIBRARY_PATH":f"{exe.parent}:/opt/cuda/lib64"}
    log=open(S/f"{name}.log","w")
    p=subprocess.Popen([str(exe),"--model",M,"--jobs",str(S/"jobs.jsonl"),"--jobs-out",str(od),*extra],stdout=log,stderr=log,env=env)
    pk=0;t0=time.time()
    while p.poll() is None and time.time()-t0<180: pk=max(pk,int(vram() or 0));time.sleep(.5)
    if p.poll() is None: p.kill();print(name,"TIMEOUT")
    print(f"{name:14} rc={p.returncode} peak_vram={pk} wall={time.time()-t0:.0f}s");print(subprocess.getoutput(f"grep -E '^.jobs. [0-9]|FAIL|rror|plan|cpu_ffn' {S}/{name}.log | cut -c1-420 | tail -12"),flush=True)
    for k in P:
        b=od/f"{k}.tf.bin"
        if b.exists():
            d=b.read_bytes();n,K=struct.unpack("<ii",d[:8]);top=struct.unpack(f"<{n*K}i",d[8:8+4*n*K]);a=sum(top[i*K]==ref[k][i] for i in range(n))
            print(f"   teacher-forced top-1 vs llama.cpp greedy, {k}: {a}/{n}")
if sys.argv[1]=="llama":
    r=llama("l-plain",["-c","65536"]);json.dump(r,open(S/"ref.json","w"))
    llama("l-graphopt",["-c","65536"],{"GGML_CUDA_GRAPH_OPT":"1"})
    llama("l-ngram",["-c","65536","--spec-type","ngram-mod"])
    llama("l-dflash16k",["-c","16384","-ub","128","-md",D,"--spec-type","draft-dflash2","-ngld","99","--spec-draft-n-max","8"])
elif sys.argv[1]=="fit":
    n=["--cpu-ffn","0","--draft",D]
    strata("f-32k-q8",["--ctx","32768","--kv","q8_0",*n])
    strata("f-64k-q8",["--ctx","65536","--kv","q8_0",*n])
    strata("f-32k-q8-k4",["--ctx","32768","--kv","q8_0","--draft-k","4",*n])
elif sys.argv[1]=="iq2s":   # QUANT=IQ2_S; top-1 is against the IQ3_XXS llama.cpp greedy text
    c=["--ctx","65536"]
    strata("q2-s-plain",c+["--suffix","0"]);strata("q2-draft",c+["--draft",D]);strata("q2-draft-k4",c+["--draft",D,"--draft-k","4"])
    llama("q2-l-dflash",["-c","32768","-ub","256","-md",D,"--spec-type","draft-dflash2","-ngld","99","--spec-draft-n-max","8"])
elif sys.argv[1]=="xxsfit":
    D2=str(pathlib.Path.home()/"models/prakharprasad/Muse-Glimmer-1.5-30B-DFlash2-Q2_K_S-MIX-GGUF/dflash-Muse-Glimmer-1.5-30B-Q2_K_S-MIX.gguf")
    c=["--ctx","65536"]
    strata("x-small-k4",c+["--draft",D2,"--draft-k","4"])
    strata("x-small-k15",c+["--draft",D2])
    strata("x-small-k4-q8",c+["--draft",D2,"--draft-k","4","--kv","q8_0"])
    os.environ["GLIMMER_KV_RESIDENT"]="0"   # official draft, all global KV in host RAM
    strata("x-off-kvhost-k4",c+["--draft",D,"--draft-k","4","--cpu-ffn","0","--prefill-chunk","128"])
elif sys.argv[1]=="spill":
    strata("s-draft-clean",["--ctx","65536","--draft",D])
else:
    c=["--ctx","65536"]
    strata("s-plain",c+["--suffix","0"]);strata("s-suffix",c+["--suffix","1"])
    strata("s-draft",c+["--draft",D]);strata("s-draft-k4",c+["--draft",D,"--draft-k","4"])
