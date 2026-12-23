"""Muse Glimmer IQ3_XXS quality gate: strata-glimmer vs llama.cpp f16 KV on identical ids, teacher-forced.
usage: gate.py ARM...   ARM = ref floor q8 served served-q41 served-q41-c512 served-q41-c1024 nodraft fp16 lossless   (router must be stopped)
Strata dumps top-64 logits + logsumexp, so its KLD is over the reference's mass on those 64 ids plus one tail bucket
(a lower bound on the full KLD). `ref`/`floor`/`q8` are llama-perplexity's full-vocab numbers."""
import json,os,re,struct,subprocess,sys,time,pathlib,numpy as np
H=pathlib.Path(__file__).resolve().parent;R=H.parents[2];W=pathlib.Path("/mnt/dev/kld-tmp/glimmer")
sys.path.insert(0,str(R/"bench-models"))
import importlib;K=importlib.import_module("qwen4-strata-kld")
HM=pathlib.Path.home()/"models"
M=str(HM/"ISTA-DASLab/Muse-Glimmer-1.5-30B-GSQ-RCO-GGUF/Muse-Glimmer-1.5-30B-GSQ-RCO-IQ3_XXS.gguf")
D=str(HM/"prakharprasad/Muse-Glimmer-1.5-30B-DFlash2-Q2_K_S-MIX-GGUF/dflash-Muse-Glimmer-1.5-30B-Q2_K_S-MIX.gguf")
SETS={"short":(1024,8),"long":(6144,1)}   # long > the 2,048 sliding window
BOS=200000   # GGUF add_bos_token=true: llama-perplexity evaluates every chunk with BOS as its first token
def ram(): 
    a=int(re.search(r"MemAvailable:\s+(\d+)",open("/proc/meminfo").read())[1])//1024
    if a<12288: sys.exit(f"only {a} MiB RAM available, need 12288")
def perp(arm,extra):
    for s,(c,n) in SETS.items():
        ram();log=W/f"{arm}-{s}.log";t=time.time()
        a=[str(R/"vendor/llama.cpp-master/build/bin/llama-perplexity"),"-m",M,"-c",str(c),"-b","2048" if c>1024 else "1024","-ub","512","-ngl","99","-fa","on","--threads","10","--chunks",str(n),"--kl-divergence-base",str(W/f"ref-{s}.kld")]
        a+=["-f",str(W/f"{s}.txt")] if arm=="ref" else ["--kl-divergence"]
        rc=subprocess.run(a+extra,stdout=open(log,"w"),stderr=subprocess.STDOUT).returncode
        txt=log.read_text();print(f"{arm}-{s} rc={rc} {time.time()-t:.0f}s",flush=True)
        print("\n".join(l for l in txt.splitlines() if re.search(r"Mean +KLD|Same top|Final|99.0%|rror|add_bos",l))[-900:],flush=True)
        if arm!="ref":
            g=lambda p:float(re.search(p,txt)[1])
            row(dict(label=f"llama.cpp-{arm}-{s}",set=s,kld_mean=g(r"Mean +KLD: +([-\d.]+)"),top1_agree=g(r"Same top p: +([\d.]+)")/100,positions=n*(c//2-1),n_ctx=c,chunks=n,kld_kind="full vocab"))
def row(r):
    r={"date":"2026-12-22","profile":r.pop("profile",""),"reference":"llama.cpp b13148 f16 KV, same GGUF",**r}
    with open(H/"kld.jsonl","a") as f:f.write(json.dumps(r)+"\n")
    print({k:(round(v,5) if isinstance(v,float) else v) for k,v in r.items() if k!="positions_top1"},flush=True)
def strata(arm,extra,jobs):
    ram();od=W/arm;od.mkdir(exist_ok=True);(W/f"{arm}.jobs").write_text("\n".join(json.dumps(j) for j in jobs)+"\n")
    exe=R/"vendor/strata-glimmer/engine-0.1.90/strata-glimmer";pk=0;t=time.time()
    p=subprocess.Popen(["taskset","-c","0-11",str(exe),"--model",M,"--ctx","65536",*extra,"--jobs",str(W/f"{arm}.jobs"),"--jobs-out",str(od)],stdout=open(W/f"{arm}.log","w"),stderr=subprocess.STDOUT,env={**os.environ,"LD_LIBRARY_PATH":f"{exe.parent}:/opt/cuda/lib64"})
    while p.poll() is None:
        pk=max(pk,int(subprocess.getoutput("nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits") or 0));time.sleep(1)
        if time.time()-t>540:p.kill();print("TIMEOUT")
    print(f"{arm} rc={p.returncode} {time.time()-t:.0f}s peak_vram={pk}");print(subprocess.getoutput(f"grep -E '^.jobs.|FAIL|rror|plan|cpu_ffn' {W}/{arm}.log | cut -c1-300 | tail -14"),flush=True)
    return od
def score(arm,extra,profile=""):
    base={s:K.read_base(W/f"ref-{s}.kld") for s in SETS};jobs=[]
    for s,b in base.items():
        for c in range(b[3]):
            t=b[4][c].tolist();t[0]=BOS
            jobs.append({"id":f"{s}{c}","prompt_ids":t[:b[6]+1],"cont_ids":t[b[6]+1:],"tf":b[7],"gen":0})
    od=strata(arm,extra,jobs)
    for s,(f,n_ctx,nv0,nc,tok,nv,first,ns,sha) in base.items():
        kl=[];same=[];acc=[];racc=[];off=[]
        for c in range(nc):
            ref=K.base_chunk(f,nv,nv0,ns);d=(od/f"{s}{c}.tf.bin").read_bytes();P,k=struct.unpack("<ii",d[:8]);assert P==ns
            ids=np.frombuffer(d,np.int32,P*k,8).reshape(P,k);lg=np.frombuffer(d,np.float32,P*k,8+4*P*k).reshape(P,k);lse=np.frombuffer(d,np.float32,P,8+8*P*k)
            q=(lg-lse[:,None]).astype(np.float64);p=np.take_along_axis(ref,ids,1).astype(np.float64);pp=np.exp(p)
            pt=np.clip(1-pp.sum(1),1e-9,1);qt=np.clip(1-np.exp(q).sum(1),1e-9,1)
            kl+=list(np.where(pp>0,pp*(np.where(pp>0,p,0)-q),0).sum(1)+pt*np.log(pt/qt))
            rt=ref.argmax(1);nxt=tok[c][first+1:first+1+ns]
            same+=list(ids[:,0]==rt);acc+=list(ids[:,0]==nxt);racc+=list(rt==nxt)
            off+=[ids[i,0] not in np.argpartition(-ref[i],5)[:5] for i in range(ns)]
        n=len(kl);a=np.mean(acc);ra=np.mean(racc)
        row(dict(label=f"strata-0.1.90-{arm}-{s}",profile=profile if s=="short" else "",set=s,args=" ".join(x for x in extra if "/" not in x),kld_mean=float(np.mean(kl)),kld_median=float(np.median(kl)),kld_p99=float(np.percentile(kl,99)),top1_agree=float(np.mean(same)),pick_outside_ref_top5=float(np.mean(off)),next_token_acc=float(a),ref_next_token_acc=float(ra),binomial_se=float((ra*(1-ra)/n)**.5),positions=n,n_ctx=n_ctx,chunks=nc,kld_kind="top-64 + tail bucket (lower bound)",tokens_sha256_16=sha,positions_top1=[int(x) for x in same]))
SERVED=["--kv","q8_0","--draft",D,"--draft-k","4"]
if os.environ.get("SHIPPED"): SERVED=["--kv","q4_1","--prefill-chunk",os.environ["SHIPPED"],"--draft",D,"--draft-k","4"]   # lossless arm with the final flags; SHIPPED=<prefill chunk>
for arm in sys.argv[1:]:
    if arm=="ref":perp("ref",["-ctk","f16","-ctv","f16"])
    elif arm=="floor":perp("floor",["-ctk","f16","-ctv","f16"])
    elif arm=="q8":perp("q8",["-ctk","q8_0","-ctv","q8_0"])
    elif arm=="served":score(arm,SERVED)
    elif arm=="served-q41":score(arm,["--kv","q4_1",*SERVED[2:]])
    elif arm=="served-q41-c512":score(arm,["--kv","q4_1","--prefill-chunk","512",*SERVED[2:]],"muse-glimmer-1.5-30b")
    elif arm=="served-q41-c1024":score(arm,["--kv","q4_1","--prefill-chunk","1024",*SERVED[2:]],"muse-glimmer-1.5-30b")
    elif arm=="nodraft":score(arm,["--kv","q8_0","--suffix","0"])
    elif arm=="fp16":score(arm,["--kv","fp16","--suffix","0"])
    elif arm=="lossless":   # multi-row draft verify vs one-token decode, same KV: replay the drafted greedy text through plain decode
        ids=json.load(open(R/"logs/results/muse-glimmer-20261222/raw/ids.json"))
        o=strata("ll-draft",SERVED,[{"id":k,"prompt_ids":v,"tf":0,"gen":256} for k,v in ids.items()])
        g={k:json.load(open(o/f"{k}.gen.json"))["gen_ids"] for k in ids}
        o=strata("ll-replay",SERVED[:SERVED.index("--draft")]+["--suffix","0"],[{"id":k,"prompt_ids":ids[k],"cont_ids":g[k],"tf":len(g[k]),"gen":0} for k in ids])
        n=bad=0;gaps=[]
        for k in ids:
            d=(o/f"{k}.tf.bin").read_bytes();P,q=struct.unpack("<ii",d[:8]);t=np.frombuffer(d,np.int32,P*q,8).reshape(P,q);l=np.frombuffer(d,np.float32,P*q,8+4*P*q).reshape(P,q)
            for i in range(P):
                n+=1
                if t[i,0]!=g[k][i]:
                    w=np.where(t[i]==g[k][i])[0];bad+=1;gaps.append((k,i,float(l[i,0]-l[i,w[0]]) if len(w) else None))
        row(dict(label="strata-0.1.90-draft-verify-vs-plain"+("-shipped" if os.environ.get("SHIPPED") else ""),positions=n,draft_token_is_plain_argmax=1-bad/n,mismatches=gaps,reference_override="strata one-token decode, same KV"))
