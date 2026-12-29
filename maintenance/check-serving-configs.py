#!/usr/bin/env python3
"""Validate llama-swap.yaml and Strata/PolyStrata serving configs.

Stdlib-only guardrail (no PyYAML required). Runs cleanly both in CI (where
gitignored vendor/ trees are absent) and locally on the serving host.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
EXPECTED_TAILSCALE_HOST = "yeti-cachy.llama-alnair.ts.net"


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


profile_resolver = _load_module("profile_resolver", Path(__file__).resolve().parent / "profile_resolver.py")


def _unquote(raw: str) -> str:
    s = raw.strip()
    if len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "'" and s[-1] == "'")):
        return s[1:-1]
    return s


def parse_llama_swap_full(
    swap_path: Path,
) -> tuple[dict[str, str], dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    macros: dict[str, str] = {}
    models: dict[str, dict[str, Any]] = {}
    groups: dict[str, dict[str, Any]] = {}
    section: str | None = None
    current_model: str | None = None
    current_group: str | None = None
    model_sub: str | None = None  # "cmd" | "aliases" | None
    group_sub: str | None = None  # "members" | None

    for line in swap_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if not line.startswith(" "):
            section = stripped.rstrip(":")
            current_model = None
            current_group = None
            model_sub = None
            group_sub = None
            continue

        if section == "macros":
            m = re.match(r'^\s{2}"([^"]+)":\s*"([^"]+)"', line)
            if m:
                macros[m.group(1)] = m.group(2)
            continue

        if section == "models":
            m = re.match(r'^\s{2}"([^"]+)":\s*$', line)
            if m:
                current_model = m.group(1)
                models[current_model] = {"proxy": "", "cmd": "", "aliases": []}
                model_sub = None
                continue
            if current_model is None:
                continue
            if re.match(r"^\s{4}proxy:\s*(.+)$", line):
                models[current_model]["proxy"] = line.split("proxy:", 1)[1].strip()
                model_sub = None
            elif re.match(r"^\s{4}cmd:\s*", line):
                model_sub = "cmd"
                rest = line.split("cmd:", 1)[1].strip()
                if rest and rest not in ("|", ">", ">-", "|-"):
                    models[current_model]["cmd"] += " " + rest
            elif re.match(r"^\s{4}aliases:\s*(.*)$", line):
                rest = line.split("aliases:", 1)[1].strip()
                if rest.startswith("[") and rest.endswith("]"):
                    inner = rest[1:-1].strip()
                    if inner:
                        for item in inner.split(","):
                            val = _unquote(item)
                            if val:
                                models[current_model]["aliases"].append(val)
                    model_sub = None
                else:
                    model_sub = "aliases"
            elif model_sub == "cmd" and line.startswith("      "):
                models[current_model]["cmd"] += " " + stripped
            elif model_sub == "aliases" and re.match(r"^\s{6}-\s+(.+)$", line):
                val = _unquote(re.match(r"^\s{6}-\s+(.+)$", line).group(1))
                if val:
                    models[current_model]["aliases"].append(val)
            elif re.match(r"^\s{4}\S", line):
                model_sub = None
            continue

        if section == "groups":
            gm = re.match(r'^\s{2}("[^"]+"|[A-Za-z0-9_.-]+):\s*$', line)
            if gm:
                current_group = _unquote(gm.group(1))
                groups[current_group] = {"swap": True, "exclusive": True, "members": []}
                group_sub = None
                continue
            if current_group is None:
                continue
            if re.match(r"^\s{4}(swap|exclusive):\s*(true|false)\s*$", line):
                km = re.match(r"^\s{4}(swap|exclusive):\s*(true|false)\s*$", line)
                assert km is not None
                groups[current_group][km.group(1)] = km.group(2) == "true"
                group_sub = None
            elif re.match(r"^\s{4}members:\s*$", line):
                group_sub = "members"
            elif group_sub == "members" and re.match(r"^\s{6}-\s+(.+)$", line):
                val = _unquote(re.match(r"^\s{6}-\s+(.+)$", line).group(1))
                if val:
                    groups[current_group]["members"].append(val)
            elif re.match(r"^\s{4}\S", line):
                group_sub = None

    return macros, models, groups


def parse_llama_swap(swap_path: Path) -> tuple[dict[str, str], dict[str, dict[str, Any]]]:
    macros, models, _groups = parse_llama_swap_full(swap_path)
    return macros, models


def expand_macros(text: str, macros: dict[str, str], root: Path) -> str:
    out = text
    for k, v in macros.items():
        out = out.replace(f"${{{k}}}", v)
    out = out.replace("${env.L3MS_ROOT}", str(root))
    out = out.replace("${env.HOME}", str(Path.home()))
    return out


def validate_configs(
    root: Path = ROOT,
    *,
    local_paths: bool = False,
    expected_host: str = EXPECTED_TAILSCALE_HOST,
) -> list[str]:
    errors: list[str] = []
    swap_path = root / "llama-swap.yaml"
    if not swap_path.exists():
        return [f"Missing {swap_path}"]

    macros, models, groups = parse_llama_swap_full(swap_path)
    if "inference_port" not in macros:
        errors.append("llama-swap.yaml: missing macros.inference_port")

    alias_owners: dict[str, str] = {}
    referenced_strata_configs: set[Path] = set()
    referenced_other_configs: set[Path] = set()
    for name, cfg in models.items():
        raw_cmd = cfg["cmd"]
        raw_proxy = cfg["proxy"]
        if "${inference_port}" in raw_cmd or "${inference_port}" in raw_proxy:
            if raw_proxy != "http://127.0.0.1:${inference_port}":
                errors.append(
                    f"llama-swap.yaml [{name}]: proxy must be http://127.0.0.1:${{inference_port}} (got {raw_proxy!r})"
                )
            if "--port ${inference_port}" not in raw_cmd:
                errors.append(f"llama-swap.yaml [{name}]: missing '--port ${{inference_port}}'")
            if "--host 0.0.0.0" not in raw_cmd:
                errors.append(f"llama-swap.yaml [{name}]: missing '--host 0.0.0.0' (breaks Tailscale Web UI)")

        for alias in cfg.get("aliases", []):
            if alias in models:
                errors.append(
                    f"llama-swap.yaml [{name}]: alias {alias!r} collides with existing model ID"
                )
            elif alias in alias_owners:
                errors.append(
                    f"llama-swap.yaml [{name}]: duplicate alias {alias!r} (already defined on {alias_owners[alias]!r})"
                )
            else:
                alias_owners[alias] = name

        expanded_cmd = expand_macros(raw_cmd, macros, root)
        is_strata = "--engine strata" in raw_cmd or "strata" in raw_cmd
        for cfg_str in re.findall(r"--config\s+([^\s]+)", expanded_cmd):
            if is_strata:
                referenced_strata_configs.add(Path(cfg_str))
            else:
                referenced_other_configs.add(Path(cfg_str))

        if local_paths:
            for flag in ("-m", "--model", "--mmproj", "--spec-draft-model"):
                for match in re.findall(rf"{re.escape(flag)}\s+([^\s]+)", expanded_cmd):
                    p = Path(match)
                    if not p.exists():
                        errors.append(f"llama-swap.yaml [{name}]: missing {flag} path {p}")

    for group_name, gcfg in groups.items():
        for member in gcfg.get("members", []):
            if member not in models:
                if member in alias_owners:
                    errors.append(
                        f"llama-swap.yaml [groups.{group_name}]: member {member!r} is an alias of {alias_owners[member]!r} (use canonical model ID)"
                    )
                else:
                    errors.append(
                        f"llama-swap.yaml [groups.{group_name}]: unknown member {member!r}"
                    )
                continue
            if not gcfg.get("exclusive", True):
                mcfg = models[member]
                if "${inference_port}" in mcfg["cmd"] or "${inference_port}" in mcfg["proxy"]:
                    errors.append(
                        f"llama-swap.yaml [groups.{group_name}]: non-exclusive member {member!r} must not bind shared ${{inference_port}} (use ${{PORT}})"
                    )

    # Validate tracked Strata configs + any present referenced JSON configs
    json_targets: set[Path] = set()
    tracked_strata_dir = root / "maintenance" / "configs" / "strata"
    if tracked_strata_dir.exists():
        json_targets.update(tracked_strata_dir.glob("*.json"))
    for cfg_path in referenced_strata_configs | referenced_other_configs:
        if cfg_path.exists():
            json_targets.add(cfg_path)
        elif local_paths:
            errors.append(f"Missing referenced --config file: {cfg_path}")

    for cfg_path in sorted(json_targets):
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"{cfg_path}: invalid JSON ({exc})")
            continue

        # Enforce allowed_hosts only on active Strata / PolyStrata configs
        if cfg_path in referenced_strata_configs:
            allowed = data.get("allowed_hosts")
            if not isinstance(allowed, list) or expected_host not in allowed:
                errors.append(
                    f"{cfg_path}: missing {expected_host!r} in allowed_hosts (breaks Tailscale DNS rebinding check)"
                )
            if local_paths:
                exe = Path(data.get("exe") or "")
                if "adastrata-releases" in exe.parts:
                    if exe.is_symlink() or not exe.is_file() or not os.access(exe, os.X_OK):
                        errors.append(f"{cfg_path}: missing or invalid pinned executable {exe}")
                    else:
                        with exe.open("rb") as stream:
                            if hashlib.file_digest(stream, "sha256").hexdigest() != exe.parent.name:
                                errors.append(f"{cfg_path}: release checksum mismatch for {exe}")
                for key in ("tokenizer",):
                    val = data.get(key)
                    if isinstance(val, str) and not Path(val).exists():
                        errors.append(f"{cfg_path}: missing {key} path {val}")
                vision = data.get("vision")
                if isinstance(vision, dict):
                    for vk in ("mmproj", "model"):
                        vv = vision.get(vk)
                        if isinstance(vv, str) and not Path(vv).exists():
                            errors.append(f"{cfg_path}: missing vision.{vk} path {vv}")
                args = data.get("args")
                if isinstance(args, list):
                    for i, token in enumerate(args):
                        if token in ("--model", "--ple-model") and i + 1 < len(args):
                            mp = Path(args[i + 1])
                            if not mp.exists():
                                errors.append(f"{cfg_path}: missing {token} path {mp}")

    return errors


def _build_name(binary: Path) -> str:
    """Same naming as maintenance/gen-serve-schema.py."""
    parts = binary.parts
    vendor = parts[parts.index("vendor") + 1] if "vendor" in parts else binary.parent.name
    return vendor if binary.name == "llama-server" else f"{vendor}-{binary.name}"


def load_schemas(root: Path) -> tuple[dict[str, dict[str, dict]], dict]:
    """{build: {flag or alias: spec}} from schemas/serve, plus the overlay.
    Overlay flags count as known for every build of their engine: they cover
    what a build parses without listing (Strata's `--mtp`)."""
    folder = root / "schemas" / "serve"
    overlay_path = folder / "overlay.json"
    overlay = json.loads(overlay_path.read_text()) if overlay_path.exists() else {}
    builds: dict[str, dict[str, dict]] = {}
    for path in sorted(folder.glob("*.json")):
        if path.name == "overlay.json":
            continue
        schema = json.loads(path.read_text())
        known: dict[str, dict] = {}
        for spec in schema.get("flags", []):
            for name in spec["flags"] + spec.get("negations", []):
                known[name] = spec
        for extra in overlay.get(schema.get("engine"), []):
            known.setdefault(extra["flag"], {"flags": [extra["flag"]], "kind": extra.get("kind", "unknown"),
                                             "choices": extra.get("choices", [])})
        builds[schema["build"]] = known
    return builds, overlay


def _check_value(where: str, flag: str, spec: dict, value: str | None, errors: list[str]) -> None:
    choices = spec.get("choices") or []
    if spec.get("kind") != "enum" or not choices or value is None or value.startswith("${"):
        return
    # Some enums take a comma list (`--spec-type ngram-mod,draft-mtp`).
    bad = [part for part in value.split(",") if part not in choices]
    if bad:
        errors.append(f"{where}: {flag} {value!r} is not one of {', '.join(choices)}")


def validate_flags(root: Path, macros: dict[str, str], models: dict[str, dict[str, Any]]) -> list[str]:
    """Every flag an entry passes must exist in its engine build's schema
    (schemas/serve, from maintenance/gen-serve-schema.py), and enum values
    must be allowed. Builds without a schema are skipped, not failed."""
    builds, overlay = load_schemas(root)
    if not builds:
        return []
    env_specs = {item["name"]: item for item in overlay.get("strata_env", [])}
    errors: list[str] = []
    flag_token = re.compile(r"--?[A-Za-z][A-Za-z0-9-]*")
    for name, cfg in models.items():
        tokens = expand_macros(cfg["cmd"], macros, root).split()
        server = next((i for i, t in enumerate(tokens) if t.endswith("llama-server")), None)
        if server is not None:
            build = _build_name(Path(tokens[server]))
            known = builds.get(build)
            if known is None:
                continue
            args = tokens[server + 1:]
            for i, token in enumerate(args):
                if not flag_token.fullmatch(token):
                    continue
                spec = known.get(token)
                if spec is None:
                    errors.append(f"llama-swap.yaml [{name}]: {token} is not a flag of {build}")
                    continue
                value = args[i + 1] if i + 1 < len(args) and not flag_token.fullmatch(args[i + 1]) else None
                _check_value(f"llama-swap.yaml [{name}]", token, spec, value, errors)
            continue
        for config in re.findall(r"--config\s+([^\s]+)", " ".join(tokens)):
            cfg_path, _source = profile_resolver.resolve_strata_config_path(config, macros, root)
            if cfg_path is None:
                continue
            try:
                data = json.loads(cfg_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            exe = data.get("exe")
            known = builds.get(_build_name(Path(exe))) if exe else None
            if known is None:
                continue
            where = f"{cfg_path.name} [{name}]"
            args = [str(arg) for arg in data.get("args", [])]
            for i, token in enumerate(args):
                if not token.startswith("--"):
                    continue
                spec = known.get(token)
                if spec is None:
                    errors.append(f"{where}: {token} is not a flag of {_build_name(Path(exe))}")
                    continue
                value = args[i + 1] if i + 1 < len(args) and not args[i + 1].startswith("--") else None
                _check_value(where, token, spec, value, errors)
            for key, value in (data.get("env") or {}).items():
                if key in env_specs:
                    _check_value(where, key, env_specs[key], str(value), errors)
    return sorted(set(errors))


def validate_resolved_profiles(
    root: Path = ROOT,
    *,
    local_paths: bool = False,
) -> list[str]:
    """Verify resolved profile invariants, Strata mirror parity, and dashboard regeneration."""
    errors: list[str] = []
    swap_path = root / "llama-swap.yaml"
    if not swap_path.exists():
        return []

    resolved_all = profile_resolver.resolve_all_profiles(root=root)
    profiles = resolved_all["profiles"]
    macros = resolved_all["macros"]

    for preload_id in resolved_all["preload"]:
        if preload_id not in profiles:
            errors.append(f"llama-swap.yaml [hooks.on_startup.preload]: unknown model {preload_id!r}")
        elif profiles[preload_id]["runtime"]["disabled"]:
            errors.append(f"llama-swap.yaml [hooks.on_startup.preload]: preloaded model {preload_id!r} is disabled")

    tracked_dir = root / "maintenance" / "configs" / "strata"
    has_dashboard = (root / "docs" / "dashboard-meta.json").is_file()

    for pid, resolved in profiles.items():
        contract = resolved["contract"]
        runtime = resolved["runtime"]
        if contract["engine"]["kind"] in {"strata", "polystrata"} and contract["engine"]["config"]:
            if runtime["config_source"] == "missing":
                if local_paths or has_dashboard:
                    errors.append(
                        f"llama-swap.yaml [{pid}]: unresolved Strata config {contract['engine']['config']!r} "
                        "(missing from both vendor/ and maintenance/configs/strata/)"
                    )
                continue

            # When a live vendor config exists alongside tracked mirrors, enforce parity so CI
            # (which uses maintenance/configs/strata/) and the serving host compute identical signatures.
            cfg_token = contract["engine"]["config"]
            expanded_live = Path(
                profile_resolver.expand_macros_for_fs(
                    f"${{env.L3MS_ROOT}}/{cfg_token}" if cfg_token.startswith("vendor/") else cfg_token,
                    macros,
                    root,
                )
            )
            tracked_mirror = tracked_dir / expanded_live.name
            if expanded_live.is_file():
                if tracked_mirror.is_file():
                    try:
                        live_json = json.loads(expanded_live.read_text(encoding="utf-8"))
                        mirror_json = json.loads(tracked_mirror.read_text(encoding="utf-8"))
                    except (OSError, json.JSONDecodeError) as exc:
                        errors.append(f"Strata config JSON error for [{pid}]: {exc}")
                    else:
                        if live_json != mirror_json:
                            errors.append(
                                f"llama-swap.yaml [{pid}]: live {expanded_live.relative_to(root)} drifted from "
                                f"tracked mirror {tracked_mirror.relative_to(root)}"
                            )
                elif local_paths and tracked_dir.is_dir():
                    errors.append(
                        f"llama-swap.yaml [{pid}]: missing tracked mirror {tracked_mirror.relative_to(root)} "
                        f"for live {expanded_live.relative_to(root)}"
                    )

    if has_dashboard:
        gen_path = root / "docs" / "generate_dashboard_data.py"
        if gen_path.is_file():
            dashboard_mod = _load_module("generate_dashboard_data_check", gen_path)
            try:
                rendered, _payload = dashboard_mod.render_dashboard_js(root=root)
            except SystemExit as exc:
                errors.append(f"dashboard contract check failed: {exc}")
            else:
                checked_in_path = root / "docs" / "generated-models.js"
                if not checked_in_path.is_file():
                    errors.append("Missing docs/generated-models.js")
                elif checked_in_path.read_text(encoding="utf-8") != rendered:
                    errors.append(
                        "docs/generated-models.js does not match in-memory regeneration "
                        "(run `python3 docs/generate_dashboard_data.py`)"
                    )
    return errors


SCRIPT_AREAS = ("bench-models", "maintenance")
SCRIPT_TIERS = ("supported", "experimental", "archive")
SCRIPT_SUFFIXES = (".sh", ".py", ".c")
MAINTAINED_MAINTENANCE_SUBDIRS = ("colab", "eval", "finetune")
BENCH_ENV_PROVIDERS = (
    "bench-env.sh",
    "run-llama-bench.sh",
    "run-llama-fit-bench.sh",
    "run-ik-llama-bench.sh",
    "bench-strata-tuning-ab.sh",
    "inkling-quality.sh",
)
HEAVY_SLOT_PROVIDERS = (
    "require_heavy_slot",
    "run-llama-bench.sh",
    "run-llama-fit-bench.sh",
    "run-ik-llama-bench.sh",
    "bench-strata-tuning-ab.sh",
    "inkling-quality.sh",
)


def _valid_script_parents(area: str, status: str) -> tuple[Path, ...]:
    if status != "supported":
        return (Path(area) / status,)
    if area == "maintenance":
        return (Path("maintenance"), *(Path("maintenance") / sub for sub in MAINTAINED_MAINTENANCE_SUBDIRS))
    return (Path(area),)


def _discover_area_scripts(root: Path) -> set[str]:
    found: set[str] = set()
    for area in SCRIPT_AREAS:
        for status in SCRIPT_TIERS:
            for rel_parent in _valid_script_parents(area, status):
                folder = root / rel_parent
                if not folder.is_dir():
                    continue
                for item in folder.iterdir():
                    if item.is_file() and item.suffix in SCRIPT_SUFFIXES:
                        found.add(item.relative_to(root).as_posix())
    return found


def _check_supported_shell_invariants(
    rel_path: str,
    area: str,
    text: str,
    entry: dict[str, Any],
    *,
    bash_bin: str | None,
    full_path: Path,
) -> list[str]:
    errors: list[str] = []
    if bash_bin is not None:
        proc = subprocess.run([bash_bin, "-n", str(full_path)], capture_output=True, text=True)
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout).strip().splitlines()[0] if (proc.stderr or proc.stdout).strip() else "syntax error"
            errors.append(f"{rel_path}: failed bash -n ({detail})")

    non_comment = [line for line in text.splitlines() if not line.lstrip().startswith("#")]
    code = "\n".join(non_comment)
    name = Path(rel_path).name

    if area == "bench-models":
        if entry.get("bench_env") and not any(tok in text for tok in BENCH_ENV_PROVIDERS):
            errors.append(f"{rel_path}: supported bench harness must source bench-env.sh or a shared runner")
        if entry.get("heavy_slot") and not any(tok in text for tok in HEAVY_SLOT_PROVIDERS):
            errors.append(f"{rel_path}: heavy_slot=true script must call require_heavy_slot or a guarded runner")
        if name not in ("bench-env.sh", "test-heavy-slot.sh"):
            if re.search(r"^\s*(systemctl --user (?:stop|start) llama-swap\.service|trap 'systemctl --user)", code, re.M):
                errors.append(f"{rel_path}: supported bench harness must use require_router_down instead of stopping/starting llama-swap directly")
            if "awk '/MemAvailable/" in code:
                errors.append(f"{rel_path}: supported bench harness must use require_heavy_slot instead of an ad-hoc MemAvailable loop")
            if re.search(r"\b(router_was_active|restore_router)\b", code):
                errors.append(f"{rel_path}: supported bench harness must use bench-env.sh router helpers")
            settled = False
            for idx, line in enumerate(text.splitlines(), 1):
                if line.lstrip().startswith("#"):
                    continue
                if "require_router_down" in line:
                    settled = True
                    continue
                if settled and re.match(r"^\s*trap\s+.*\bEXIT\b", line):
                    errors.append(f"{rel_path}:{idx}: EXIT trap after require_router_down drops router restore")
    elif area == "maintenance" and name != "l3ms-ctl.sh":
        if re.search(r"^\s*systemctl --user (?:stop|start) llama-swap\.service", code, re.M):
            errors.append(f"{rel_path}: supported maintenance script must not stop/start llama-swap.service directly")

    return errors


def validate_script_manifest(root: Path = ROOT, *, check_syntax: bool = True) -> list[str]:
    """Validate maintenance/scripts-manifest.json against bench-models/ and maintenance/."""
    manifest_path = root / "maintenance" / "scripts-manifest.json"
    if not manifest_path.is_file():
        return [f"Missing script manifest {manifest_path}"]
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return [f"{manifest_path}: invalid JSON ({exc})"]

    if manifest.get("schema_version") != 1 or not isinstance(manifest.get("scripts"), list):
        return [f"{manifest_path}: expected schema_version=1 and scripts list"]

    errors: list[str] = []
    seen: set[str] = set()
    bash_bin = shutil.which("bash") if check_syntax else None

    for idx, entry in enumerate(manifest["scripts"]):
        if not isinstance(entry, dict):
            errors.append(f"{manifest_path}: scripts[{idx}] must be an object")
            continue
        rel_path = entry.get("path")
        area = entry.get("area")
        status = entry.get("status")
        if not isinstance(rel_path, str) or not rel_path:
            errors.append(f"{manifest_path}: scripts[{idx}] missing path")
            continue
        if rel_path in seen:
            errors.append(f"{manifest_path}: duplicate entry {rel_path}")
            continue
        seen.add(rel_path)
        if area not in SCRIPT_AREAS:
            errors.append(f"{rel_path}: invalid area {area!r}")
            continue
        if status not in SCRIPT_TIERS:
            errors.append(f"{rel_path}: invalid status {status!r}")
            continue

        valid_parents = _valid_script_parents(area, status)
        if Path(rel_path).parent not in valid_parents:
            allowed = ", ".join(f"{p.as_posix()}/" for p in valid_parents)
            errors.append(
                f"{rel_path}: status {status!r} requires directory {allowed}"
            )
            continue

        full_path = root / rel_path
        if not full_path.is_file():
            errors.append(f"{manifest_path}: missing file {rel_path}")
            continue

        if status == "supported" and rel_path.endswith(".sh"):
            text = full_path.read_text(encoding="utf-8", errors="replace")
            errors.extend(
                _check_supported_shell_invariants(
                    rel_path,
                    area,
                    text,
                    entry,
                    bash_bin=bash_bin,
                    full_path=full_path,
                )
            )

    for rel_path in sorted(_discover_area_scripts(root) - seen):
        errors.append(f"{rel_path}: unclassified script missing from maintenance/scripts-manifest.json")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate L3MS llama-swap and Strata/PolyStrata configs")
    parser.add_argument(
        "--local-paths",
        action="store_true",
        help="Also verify referenced model files and vendor configs exist on this host",
    )
    parser.add_argument("--root", type=Path, default=ROOT, help="Repository root")
    args = parser.parse_args()

    errors = validate_configs(root=args.root, local_paths=args.local_paths)
    macros, models, _ = parse_llama_swap_full(args.root / "llama-swap.yaml")
    errors += validate_flags(args.root, macros, models)
    errors += validate_resolved_profiles(root=args.root, local_paths=args.local_paths)
    errors += validate_script_manifest(root=args.root)
    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        print(f"Serving config check failed ({len(errors)} issue(s)).", file=sys.stderr)
        return 1

    manifest = json.loads((args.root / "maintenance" / "scripts-manifest.json").read_text(encoding="utf-8"))
    counts = {tier: 0 for tier in SCRIPT_TIERS}
    for entry in manifest.get("scripts", []):
        tier = entry.get("status")
        if tier in counts:
            counts[tier] += 1
    mode = "with local path verification" if args.local_paths else "syntax & invariants"
    print(
        f"Serving config check passed ({mode}; scripts: "
        f"{counts['supported']} supported, {counts['experimental']} experimental, {counts['archive']} archive)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
