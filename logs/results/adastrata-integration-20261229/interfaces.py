"""Compare a local develop build with the serving binaries from the L3MS root."""

import hashlib
import json
import re
import runpy
import subprocess
from pathlib import Path

schema = runpy.run_path("maintenance/gen-serve-schema.py")
for target in ["build/strata", "build/strata-poly", "build-ncx/strata-nemochonk"]:
    ncx = "nemochonk" in target
    control = Path(
        "vendor/strata-ncx-0244/build-ada/strata-nemochonk"
        if ncx
        else "vendor/polystrata-lean/" + target
    )
    candidate = Path("vendor/adastrata-integration") / target

    def flags(binary):
        # CUDA fatbins contain accidental short ASCII matches in the instruction stream.
        text = subprocess.check_output(
            ["readelf", "-p", ".rodata", binary], text=True, errors="replace"
        )
        return set(re.findall(r"\]  (--[a-z][a-z0-9-]*)$", text, re.MULTILINE))

    def interface(binary, ncx=ncx):
        if ncx:
            return None
        result = subprocess.run(
            [binary, "--help"], capture_output=True, text=True, check=False
        )
        return schema["parse_strata_help"](result.stdout + result.stderr)

    def version(binary):
        return subprocess.run(
            [binary, "--version"],
            stderr=subprocess.STDOUT,
            stdout=subprocess.PIPE,
            text=True,
            timeout=15,
            check=False,
        ).stdout.splitlines()[0]

    live = interface(control)
    new = interface(candidate)
    print(
        json.dumps(
            {
                "target": target,
                "control_version": version(control),
                "candidate_version": version(candidate),
                "documented_count": len(live or []),
                "documented_equal": live == new if live else None,
                "rodata_flags": len(flags(candidate)),
                "removed": sorted(flags(control) - flags(candidate)),
                "added": sorted(flags(candidate) - flags(control)),
                "architectures": sorted(
                    set(
                        re.findall(
                            r"sm_[0-9]+",
                            subprocess.check_output(
                                ["cuobjdump", "--list-elf", candidate], text=True
                            ),
                        )
                    )
                ),
                "sha256": hashlib.sha256(candidate.read_bytes()).hexdigest(),
            }
        ),
        flush=True,
    )
