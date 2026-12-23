"""Run one sweep arm: probe.py's correctness gate, then steady.py's steady-state decode probe.

probe.py locates its arm config through `Path(__file__).parent / "configs"`, so we point that
module global at a proxy file in sweep/ and leave the original untouched. Everything else
(warm-up question, the six scored prompts, ephemeral loopback port, /proc/<pid>/io ledger,
watchdog) is probe.py's own code path; steady.py reuses those helpers and appends TG_WARMUP +
TG_PROBES long greedy generations as the decode metric.
"""

import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import probe  # noqa: E402  (parent of sweep/ holds probe.py)
import steady  # noqa: E402  (this directory; adds the steady-state phase)


def main(argv):
    if len(argv) != 5:
        sys.exit("usage: sweep_runner.py NAME OUTDIR FLAGS ENV")
    name, out, flags, env = argv[1], Path(argv[2]), argv[3], argv[4]
    if not name.replace("_", "").isalnum() or name != name.lower() or not name[0].isalpha():
        sys.exit(f"arm name must be ^[a-z][a-z0-9_]*$: {name!r}")

    args = [a for a in flags.split() if a]
    for item in (os.environ.get("NC_SWEEP_BASE_ENV", "") + " " + env).split():
        key, _, value = item.partition("=")
        if not key:
            continue
        os.environ[key] = value

    configs = HERE / "configs"
    configs.mkdir(exist_ok=True)
    (configs / f"{name}.json").write_text(json.dumps({"engine": "strata", "args": args}) + "\n")

    # Redirect probe.py's config lookup to sweep/configs/ without editing probe.py.
    proxy = HERE / ".probe_config_proxy.py"
    proxy.write_text("# config lookup proxy for probe.py\n")
    probe.__file__ = str(proxy)

    out.mkdir(parents=True, exist_ok=True)
    steady.run(name, out)


if __name__ == "__main__":
    main(sys.argv)
