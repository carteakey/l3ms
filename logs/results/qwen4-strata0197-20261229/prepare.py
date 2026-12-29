"""Write the test configs. gsq/ud differ only in the first shard; 97 = Strata 0.1.97, 89 = the live engine."""
import json, os, shutil
O = os.path.dirname(os.path.abspath(__file__)); R = os.path.abspath(O + "/../../.."); V = R + "/vendor/strata-q4-next"
live = json.load(open(V + "/strata-qwen4-35b-a3b-iq3xxs-df2-k8v4-vision.json")); ud = json.load(open(R + "/logs/results/qwen4-ud35-iq3xxs-20261228/cfg-ud.json"))
E97 = V + "/components/shapes/q4_lite/engine/0.1.97-linux-x86_64-cuda-cuda13"; C97 = V + "/components/control/0.1.97"
prof = live["args"][live["args"].index("--expert-profile") + 1]; os.makedirs(O + "/profiles", exist_ok=True)
for name, base, new, env in (("old89", live, 0, {}), ("fix89", live, 0, live["env"]), ("gsq97", live, 1, {}), ("gsq97b", live, 1, {}), ("ud97", ud, 1, {})):
    c = json.loads(json.dumps(base)); c["env"] = env
    if new: c.update(exe=E97 + "/strata", cwd=C97); c["lib_dirs"][0] = E97
    c["args"][c["args"].index("--expert-profile") + 1] = shutil.copy(prof, f"{O}/profiles/{name}.bin")
    json.dump(c, open(f"{O}/cfg-{name}.json", "w"), indent=1)
