import base64, json, sys, time, urllib.request
U="http://127.0.0.1:18089/v1/chat/completions"; O,mode=sys.argv[1:3]
img=lambda p: dict(type="image_url",image_url=dict(url="data:image/png;base64,"+base64.b64encode(open(p,"rb").read()).decode()))
Z,D=img("logs/results/nemochonk-vision-128k-20261221/zebra-red.png"),img(O+"/dashboard.png")
T=lambda s: dict(type="text",text=s); U_=lambda *p: dict(role="user",content=list(p) if len(p)>1 else p[0]["text"])
text=open("logs/results/nemochonk-iq3s-strata-20261224/prompt.txt").read()
def ask(name,msgs,want,mt=700,**k):
    t=time.time()
    try: r=json.load(urllib.request.urlopen(urllib.request.Request(U,json.dumps(dict(model="x",messages=msgs,max_tokens=mt,temperature=0,**k)).encode(),{"Content-Type":"application/json"}),timeout=400))
    except urllib.error.HTTPError as e: print(f"[{name}] FAIL HTTP {e.code} {e.read()[:200]}",flush=True); return ""
    m=r["choices"][0]["message"]; a=m.get("content") or ""; tm=r.get("timings") or {}; ok=all(w.lower() in a.lower() for w in want)
    c=[x["function"] for x in m.get("tool_calls") or []]; ok=ok and (name!="real tool call" or [x["name"] for x in c]==["screenshot"]); print(f"[{name}] {'PASS' if ok else 'FAIL'} {time.time()-t:.1f}s prompt={r['usage']['prompt_tokens']} out={r['usage']['completion_tokens']} write={tm.get('predicted_per_second',0):.1f} t/s | {(a or str(c))[:150]!r} finish={r['choices'][0]['finish_reason']}",flush=True); return a
q="Which job failed, how long did it take, and what does the error line say?"
W=["unit-tests","94","418","503"]
ask("zebra",[U_(T("What exact text is written here, and what is the background colour?"),Z)],["ZEBRA-7241","red"])
a=ask("screenshot 1288x728",[U_(T(q),D)],W)
if mode in("full","tools"):
    tool=[dict(type="function",function=dict(name="screenshot",description="Take a screenshot",parameters=dict(type="object",properties={})))]
    call=dict(id="abcdef123",type="function",function=dict(name="screenshot",arguments="{}"))
    ask("picture from a tool",[U_(T("Take a screenshot and tell me: "+q)),dict(role="assistant",content="",tool_calls=[call]),dict(role="tool",tool_call_id="abcdef123",name="screenshot",content=[T("Screenshot:"),D])],W,tools=tool)
    ask("real tool call",[U_(T("Take a screenshot please."))],[],tools=tool)
    ask("text only, after pictures",[U_(T("Write a Python LRU cache class with unit tests."))],["class"],6000)
if mode=="full":
    ask("follow-up, same picture",[U_(T(q),D),dict(role="assistant",content=a),U_(T("Which jobs passed?"))],["lint","docs"])
    ask("same picture, new chat",[U_(T("What is the job number in the title?"),D)],["5831"])
    ask("two pictures",[U_(T("Give the text of the first picture and the job number of the second."),Z,D)],["ZEBRA-7241","5831"])
    ask("picture after 50K tokens",[U_(T(text[:185000]+"\n\nIgnore the text above. "+q),D)],W)
