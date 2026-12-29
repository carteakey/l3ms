"""Preflight source comparisons and protect deployed binaries."""
import json
import os
from pathlib import Path
import sys

from pin_ada import digest


def check_pair(control, candidate, experiment):
    a, b = Path(control["exe"]), Path(candidate["exe"])
    identical = a.samefile(b) or digest(a) == digest(b)
    if experiment:
        if not identical:
            raise ValueError("switch-only experiment needs identical binaries")
        before = {**os.environ, **control.get("env", {})}
        after = {**os.environ, **candidate.get("env", {})}
        if before == after:
            raise ValueError("experiment changes no effective settings")
    elif identical:
        raise ValueError("identical binaries: build a distinct candidate or select a switch-only experiment")


def check_build(root, checkout, target):
    outputs = {"strata": "build/strata", "strata-poly": "build/strata-poly",
               "ncx": "build-ncx/ncx", "strata-nemochonk": "build-ncx/strata-nemochonk"}
    protected = (root / "vendor/adastrata-releases").resolve()
    live = set()
    for name in ("polystrata-lean", "strata-ncx-0244"):
        for path in (root / "vendor" / name).glob("*.json"):
            if path.name.startswith(("strata-", "polystrata-")):
                cfg = json.loads(path.read_text())
                if isinstance(cfg, dict) and cfg.get("exe"):
                    live.add(Path(cfg["exe"]).resolve())
    for name, path in outputs.items():
        if target != "all" and name != target and not ("ncx" in path and target in ("ncx", "strata-nemochonk")):
            continue
        output = (checkout / path).resolve()
        if output.is_relative_to(protected) or output in live:
            raise ValueError(f"protected build output {output}, use a separate ADA_DIR")


if __name__ == "__main__":
    if sys.argv[1] == "build":
        check_build(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4])
    else:
        checkout = Path(os.environ["ADA_DIR"])
        rule = json.loads((checkout / "profiles/rtx4070-12gb" / (sys.argv[1] + ".json")).read_text())
        control = json.loads(Path(os.environ["CONTROL_JSON"]).read_text())
        experiment = os.environ.get("CANDIDATE_EXPERIMENT")
        changes = rule["experiments"][experiment] if experiment else {}
        check_pair(control, {"exe": control["exe"] if experiment else checkout / rule["target"],
                             "env": {**control.get("env", {}), **changes}}, experiment)
