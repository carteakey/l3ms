# Home Assistant style requests: thinking off, its own sampling, one tool.
import json, time, urllib.request
tool=[dict(type="function",function=dict(name="HassTurnOn",description="Turns on a device",parameters=dict(type="object",properties=dict(name=dict(type="string")),required=["name"])))]
for i in range(3):
    b=dict(model="home-assistant",messages=[dict(role="system",content="You control a smart home. Use the tools."),dict(role="user",content="Turn on the kitchen light")],tools=tool,reasoning_effort="off",temperature=.7,top_p=.8,top_k=20,presence_penalty=1.5,max_tokens=300)
    t=time.time(); r=json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:18089/v1/chat/completions",json.dumps(b).encode(),{"Content-Type":"application/json"}),timeout=120))
    c=[x["function"] for x in r["choices"][0]["message"].get("tool_calls") or []]
    print(f"[home assistant {i}]","PASS" if len(c)==1 and c[0]["name"]=="HassTurnOn" and "kitchen" in c[0]["arguments"].lower() else "FAIL",f"{time.time()-t:.2f}s",c,flush=True)
