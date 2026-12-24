import sys, json, difflib
from jinja2.sandbox import ImmutableSandboxedEnvironment
def mk(p):
    e = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True, extensions=["jinja2.ext.loopcontrols"])
    e.filters["tojson"] = lambda x, **k: json.dumps(x, ensure_ascii=False); e.globals["raise_exception"] = lambda m: (_ for _ in ()).throw(ValueError(m)); e.globals["strftime_now"] = lambda f: "2026-12-24"
    return e.from_string(open(p).read())
T = [dict(type="function", function=dict(name="get_weather", description="Weather of a city", parameters=dict(type="object", properties=dict(city=dict(type="string")), required=["city"])))]
C = dict(id="abc123def", type="function", function=dict(name="get_weather", arguments='{"city": "Paris"}'))
U = lambda t: dict(role="user", content=t)
cases = {"user": ([U("Hi")], None), "system+user": ([dict(role="system", content="Be brief."), U("Hi")], None),
 "multi-turn": ([U("Hi"), dict(role="assistant", content="Hello."), U("More")], None), "tools": ([U("Weather in Paris?")], T),
 "tool result": ([U("Weather in Paris?"), dict(role="assistant", content="", tool_calls=[C]), dict(role="tool", tool_call_id="abc123def", name="get_weather", content="18C")], T),
 "reasoning kept": ([U("Hi"), dict(role="assistant", content="Hello.", reasoning_content="greet"), U("More")], None)}
a, b = mk(sys.argv[1]), mk(sys.argv[2])
for n, (m, t) in cases.items():
    r = []
    for x in (a, b):
        try: r.append(x.render(messages=m, tools=t, bos_token="<s>", eos_token="</s>", reasoning_effort="high", add_generation_prompt=True))
        except Exception as e: r.append("ERROR " + repr(e))
    print(f"{n}: {'SAME' if r[0] == r[1] else 'DIFFERENT'}")
    if r[0] != r[1]: print("   strata:", r[0][:420].replace("\n", "\\n")); print("   mega  :", r[1][:420].replace("\n", "\\n"))
