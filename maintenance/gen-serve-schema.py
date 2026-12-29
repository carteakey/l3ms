#!/usr/bin/env python3
"""Generate serve-config schemas from each engine build's own --help.

Every llama-server and Strata engine that llama-swap.yaml serves with gets
schemas/serve/<build>.json: its flags, aliases, value kind, allowed values,
default, env name and help text, stamped with the binary and its git rev.
The TUI config editor and check-serving-configs.py read these; the curated
schemas/serve/overlay.json decides which flags the editor shows and how.

Run after rebuilding or swapping an engine:

    python3 maintenance/gen-serve-schema.py           # every build in use
    python3 maintenance/gen-serve-schema.py --check   # exit 1 if any is stale

--help only prints usage: it loads no model and touches no GPU memory.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "schemas" / "serve"

LLAMA_HELP_COLUMN = 40


def binaries_in_use(yaml_text: str) -> list[tuple[str, Path]]:
    """(engine, binary) for every llama-server path and Strata config exe."""
    found: dict[Path, str] = {}
    text = yaml_text.replace("${env.L3MS_ROOT}", str(ROOT))
    for match in re.finditer(r"""[^\s"']*vendor/[^\s"']+/llama-server\b""", text):
        found[Path(match.group(0))] = "llama.cpp"
    for match in re.finditer(r"""[^\s"']*vendor/[^\s"']+\.json""", text):
        config = Path(match.group(0))
        if not config.is_absolute():
            config = ROOT / config
        try:
            exe = json.loads(config.read_text()).get("exe")
        except (OSError, ValueError):
            continue
        if exe:
            found[Path(exe)] = "strata"
    return sorted(((engine, path) for path, engine in found.items()), key=lambda x: str(x[1]))


def build_name(binary: Path) -> str:
    """vendor/<dir>/…/llama-server → <dir>; Strata adds the exe name."""
    parts = binary.parts
    vendor = parts[parts.index("vendor") + 1] if "vendor" in parts else binary.parent.name
    return vendor if binary.name == "llama-server" else f"{vendor}-{binary.name}"


def git_rev(binary: Path) -> str | None:
    parts = binary.parts
    if "vendor" not in parts:
        return None
    repo = Path(*parts[: parts.index("vendor") + 2])
    if not (repo / ".git").exists():
        return None  # an unpacked bundle, not its own checkout
    result = subprocess.run(["git", "-C", str(repo), "rev-parse", "--short=10", "HEAD"],
                            capture_output=True, text=True)
    return result.stdout.strip() or None


def kind_of(arg: str | None, choices: list[str]) -> str:
    if arg is None:
        return "toggle"
    if choices:
        return "enum"
    upper = arg.strip("<>[]").upper()
    if upper in {"N", "NUM", "INT", "SEED", "PORT", "MIB", "TOKENS", "CELLS"}:
        return "int"
    if upper in {"P", "F", "FLOAT", "FRAC", "RATIO", "SCALE"}:
        return "float"
    if upper in {"PATH", "FILE", "FNAME", "DIR", "FILENAME"} or "PATH" in upper or "FILE" in upper:
        return "path"
    return "text"


def split_choices(arg: str | None) -> list[str]:
    """`[on|off|auto]`, `fp16|int8`, `none,draft-mtp,…` → their values."""
    if not arg:
        return []
    bare = arg.strip("[]")
    for sep in ("|", ","):
        if sep in bare:
            values = [value for value in bare.split(sep) if value]
            # Only literal words are choices; `<pattern>=<type>,...` is a format.
            # `MiB0,MiB1,...` is a format, not values.
            if "..." not in values and all(re.fullmatch(r"[A-Za-z0-9_.+-]+", value) for value in values):
                return values
            return []
    return []


# ----------------------------------------------------------------- llama.cpp

def parse_llama_help(text: str) -> list[dict]:
    flags: list[dict] = []
    section = ""
    current: dict | None = None
    help_lines: list[str] = []

    def finish():
        if current is None:
            return
        body = " ".join(line.strip() for line in help_lines).strip()
        # `--load-mode MODE` lists its values as `- auto: …` bullet lines.
        bullets = [m.group(1) for line in help_lines if (m := re.match(r"^\s+- ([a-z0-9+_-]+):", line))]
        if bullets and not current["choices"]:
            current["choices"] = bullets
        env = re.search(r"\(env: ([A-Z0-9_]+)\)", body)
        default = re.search(r"\(default: ([^)]*)\)", body)
        allowed = re.search(r"allowed values: ([^()]+?)(?:\(|$)", body)
        if allowed and not current["choices"]:
            current["choices"] = [v.strip() for v in allowed.group(1).split(",") if v.strip()]
        current["kind"] = kind_of(current["arg"], current["choices"])
        current["env"] = env.group(1) if env else None
        current["documented"] = True
        # `0, 0 = loaded from model` → `0`: the value, not its explanation.
        current["default"] = default.group(1).split(",")[0].strip().strip("'\"") if default else None
        help_text = re.sub(r"\s*\((env|default): [^)]*\)", "", body)
        current["help"] = re.sub(r"\s*allowed values: [^()]+", "", help_text).strip()
        if current["kind"] == "int" and current["default"] and "." in current["default"]:
            current["kind"] = "float"  # `--temp N (default: 0.80)`
        flags.append(current)

    for line in text.splitlines():
        heading = re.match(r"^-{3,} (.+?) -{3,}$", line)
        if heading:
            finish()
            current, help_lines = None, []
            section = heading.group(1).replace(" params", "")
            continue
        if line.startswith("-"):
            finish()
            # Help text starts at a fixed column; a flag wider than that puts
            # its help on the next line.
            if len(line) > LLAMA_HELP_COLUMN and line[LLAMA_HELP_COLUMN - 2:LLAMA_HELP_COLUMN] == "  ":
                head, rest = line[:LLAMA_HELP_COLUMN], line[LLAMA_HELP_COLUMN:]
            else:
                head, rest = line, ""
            names = [part.strip() for part in re.split(r",\s+(?=-)", head.strip()) if part.strip()]
            arg = None
            last = names[-1].split()
            if len(last) > 1:
                names[-1], arg = last[0], " ".join(last[1:])
            names = [name.split()[0] for name in names]
            negations = [name for name in names if name.startswith("--no-")]
            positives = [name for name in names if not name.startswith("--no-")] or names
            current = {
                "flags": positives,
                "negations": negations,
                "arg": arg,
                "choices": split_choices(arg),
                "section": section,
            }
            help_lines = [rest]
            continue
        if current is not None and line.startswith(" "):
            help_lines.append(line)
    finish()
    return flags


# ----------------------------------------------------------------- Strata

def parse_strata_help(text: str) -> list[dict]:
    by_flag: dict[str, dict] = {}
    current: dict | None = None
    for line in text.splitlines():
        entry = re.match(r"^  (--[a-z0-9][a-z0-9-]*)(?: ([^\s].*?))?(?:\s{2,}(.*))?$", line)
        if entry:
            name, arg, help_text = entry.group(1), entry.group(2), entry.group(3) or ""
            choices = split_choices(arg)
            literal = arg if arg and not choices and re.fullmatch(r"[a-z0-9_]+", arg) else None
            existing = by_flag.get(name)
            if existing:
                # A flag listed once per value (`--kv q4_0`, `--kv k8v4`): its
                # one-word arguments are values. Listed once, a word like
                # `--kv fmt` is just the argument's name.
                first = existing.pop("literal", None)
                for value in [first, literal, *choices]:
                    if value and value not in existing["choices"]:
                        existing["choices"].append(value)
                existing["kind"] = kind_of(existing["arg"], existing["choices"])
                current = None
                continue
            current = {"flags": [name], "negations": [], "arg": arg, "choices": choices, "literal": literal,
                       "section": "", "env": None, "default": None, "help": help_text.strip()}
            current["kind"] = kind_of(arg, choices)
            by_flag[name] = current
            continue
        if current is not None and line.startswith("    "):
            current["help"] = (current["help"] + " " + line.strip()).strip()
        elif not line.startswith(" "):
            current = None
    for flag in by_flag.values():
        flag.pop("literal", None)
        flag["documented"] = True
        # Prose like "Default: the whole --max-context" is not a value: keep
        # only numbers and the flag's own choices.
        for match in re.finditer(r"[Dd][Ee][Ff][Aa][Uu][Ll][Tt]:? ([A-Za-z0-9_.]+)", flag["help"]):
            value = match.group(1).rstrip(".")
            if re.fullmatch(r"-?[0-9.]+", value) or value in flag["choices"]:
                flag["default"] = value
                break
    return list(by_flag.values())


# ----------------------------------------------------------------- main

def strata_hidden_flags(binary: Path, documented: list[dict]) -> list[dict]:
    """Flags the engine parses but its --help leaves out (`--pcie-frac`,
    `--expert-cache` on some builds), read from the binary's string table.
    Their type is unknown; the overlay supplies it for the ones it shows."""
    known = {name for flag in documented for name in flag["flags"]}
    result = subprocess.run(["strings", "-n", "4", str(binary)], capture_output=True, text=True)
    names = sorted({line for line in result.stdout.splitlines()
                    if re.fullmatch(r"--[a-z][a-z0-9]*(?:-[a-z0-9]+)*", line)} - known)
    return undocumented_flags(names)


def undocumented_flags(names: list[str]) -> list[dict]:
    return [{"flags": [name], "negations": [], "arg": None, "choices": [], "section": "",
             "kind": "unknown", "env": None, "default": None, "help": "", "documented": False}
            for name in names]


def strata_without_help(binary: Path) -> list[dict]:
    # ncx and Glimmer expose no parseable flag table. Use the host's .rodata
    # only, as CUDA fatbins can contain accidental short ASCII matches.
    text = subprocess.check_output(["readelf", "-p", ".rodata", binary], text=True, errors="replace")
    names = set(re.findall(r"\]  (--[a-z][a-z0-9-]*)$", text, re.MULTILINE))
    if len(names) < 10 or not {"--model", "--serve", "--ctx"} <= names:
        raise RuntimeError(f"{binary}: unrecognized serving interface")
    flags = []
    if binary.name == "strata-nemochonk":
        # ncx_main.cu parse_kv_type_str. The compiler inlines this short flag.
        names.discard("--kv")
        flags = parse_strata_help("  --kv bf16|BF16|q8|q8_0|Q8_0|q4|q4_0|Q4_0  KV cache type")
        flags[0]["documented"] = False
    return flags + undocumented_flags(sorted(names))


def generate(engine: str, binary: Path) -> dict:
    result = subprocess.run([str(binary), "--help"], capture_output=True, text=True, timeout=60)
    text = result.stdout + result.stderr
    flags = parse_llama_help(text) if engine == "llama.cpp" else parse_strata_help(text)
    if not flags and engine == "strata" and binary.name in {"strata-nemochonk", "strata-glimmer"}:
        flags = strata_without_help(binary)
    elif len(flags) < 10:
        raise RuntimeError(f"{binary}: --help yielded only {len(flags)} flags")
    elif engine == "strata":
        flags += strata_hidden_flags(binary, flags)
    # A worktree can use the serving checkout's absolute vendor paths.
    relative = Path(*binary.parts[binary.parts.index("vendor"):]) if "vendor" in binary.parts else os.path.relpath(binary, ROOT)
    return {
        "engine": engine,
        "build": build_name(binary),
        "binary": str(relative),
        "rev": git_rev(binary),
        "flags": sorted(flags, key=lambda f: f["flags"][0].lstrip("-")),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true", help="report stale or missing schemas, write nothing")
    args = parser.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    stale = 0
    # Two versions of one build can be live at once; paths are sorted, so the newest one wins.
    builds = {build_name(b): (e, b) for e, b in binaries_in_use((ROOT / "llama-swap.yaml").read_text())}
    for name, (engine, binary) in builds.items():
        target = OUT / f"{name}.json"
        if not binary.exists():
            print(f"skip  {name}: {os.path.relpath(binary, ROOT)} is not built")
            continue
        try:
            schema = generate(engine, binary)
        except (RuntimeError, OSError, subprocess.TimeoutExpired) as error:
            print(f"fail  {name}: {error}", file=sys.stderr)
            stale += 1
            continue
        text = json.dumps(schema, indent=1, ensure_ascii=False) + "\n"
        old = target.read_text() if target.exists() else None
        if old == text:
            print(f"ok    {name}: {len(schema['flags'])} flags @ {schema['rev']}")
            continue
        if args.check:
            print(f"stale {name}: regenerate with maintenance/gen-serve-schema.py")
            stale += 1
            continue
        target.write_text(text)
        print(f"wrote {name}: {len(schema['flags'])} flags @ {schema['rev']}")
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
