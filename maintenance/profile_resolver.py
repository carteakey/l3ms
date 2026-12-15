#!/usr/bin/env python3
"""Canonical resolved profile contract derived from llama-swap.yaml.

Single stdlib-only source of truth shared by:
- docs/generate_dashboard_data.py (dashboard signature binding & regeneration)
- maintenance/check-serving-configs.py (CI & local serving guardrails)
- bench-models/*.sh (resolving served / fallback arms without hardcoded paths)

Mirrored bit-for-bit in Rust (`src/profile_contract.rs`). Keep the canonical
JSON fields, path normalization, and SHA-256 signature algorithm aligned with
`src/profile_contract.rs`.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
CONTRACT_SCHEMA_VERSION = 1
FINGERPRINT_SCHEMA_VERSION = 1

_QUANT_RE = re.compile(
    r"(?:^|[-_/])((?:UD-)?(?:IQ\d+_[A-Z0-9]+|Q\d+_[A-Z0-9_]+|MXFP4|NVFP4|BF16|F16|FP8))(?=$|[-_./])",
    re.IGNORECASE,
)

# Canonical flag aliases -> canonical long flag name.
_LLAMA_FLAG_ALIASES: dict[str, str] = {
    "-m": "--model",
    "-c": "--ctx-size",
    "-ctk": "--cache-type-k",
    "-ctv": "--cache-type-v",
    "-fa": "--flash-attn",
    "-ngl": "--n-gpu-layers",
    "-ncmoe": "--n-cpu-moe",
    "-b": "--batch-size",
    "-ub": "--ubatch-size",
    "-t": "--threads",
    "-nkvo": "--no-kv-offload",
}

_DRAFTER_VALUE_FLAGS = {
    "--draft",
    "--draft-model",
    "--draft-fallback",
    "--mtp",
    "--mtp-draft-vocab",
    "--spec",
    "--spec-min-p",
    "--draft-conf",
    "--draft-tap",
    "--window",
    "--lookup",
    "--spec-type",
    "--spec-draft-model",
    "--spec-draft-n-max",
    "--spec-draft-n-min",
    "--spec-ngram-mod-n-match",
    "--spec-ngram-mod-n-min",
    "--spec-ngram-mod-n-max",
}

_DRAFTER_PATH_FLAGS = {
    "--draft-model",
    "--mtp",
    "--mtp-draft-vocab",
    "--spec-draft-model",
}

_KV_CONTEXT_VALUE_FLAGS = {
    "--ctx-size",
    "--max-context",
    "--kv",
    "--kv-resident",
    "--vram-reserve-mib",
    "--pcie-frac",
    "--expert-cache",
    "--prefill",
    "--prompt-batch",
    "--loop-passes",
    "--loop-coda",
    "--cache-type-k",
    "--cache-type-v",
    "--flash-attn",
    "--fit",
    "--fit-ctx",
    "--fit-target",
    "--n-gpu-layers",
    "--n-cpu-moe",
    "--moe-cache-mib",
    "--moe-cache-cpu-share",
    "--load-mode",
    "--lazy-mode",
    "--parallel",
    "--batch-size",
    "--ubatch-size",
}

_KV_CONTEXT_BOOL_FLAGS = {
    "--kv-grow",
    "--vram-pool",
    "--loop-bf16",
    "--lock-experts",
    "--cpu-moe",
    "--vision",
    "--mmproj-offload",
    "--no-mmproj-offload",
    "--kv-offload",
    "--no-kv-offload",
    "--mmap",
    "--no-mmap",
    "--mlock",
}

_WEIGHT_VALUE_FLAGS = {
    "--model",
    "--native",
    "--native-dense-gguf",
    "--ple",
    "--ple-gguf",
    "--ple-model",
    "--pack",
    "--mmproj",
    "--loop-adapter",
    "--models",
}


def _unquote(raw: str) -> str:
    s = raw.strip()
    if len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "'" and s[-1] == "'")):
        return s[1:-1]
    return s


def _parse_scalar(value: str) -> Any:
    value = value.strip()
    if value in {"true", "false"}:
        return value == "true"
    if value.startswith('"') and value.endswith('"'):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value[1:-1]
    if value.startswith("'") and value.endswith("'"):
        return value[1:-1]
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(part) for part in inner.split(",")]
    return value


def parse_llama_swap_yaml(text: str) -> dict[str, Any]:
    """Parse macros, models, groups, and hooks.on_startup.preload from llama-swap.yaml."""
    lines = text.splitlines()
    macros: dict[str, str] = {}
    models: dict[str, dict[str, Any]] = {}
    groups: dict[str, dict[str, Any]] = {}
    preload: list[str] = []

    section: str | None = None
    current_model: str | None = None
    current_group: str | None = None
    in_preload = False
    index = 0

    while index < len(lines):
        line = lines[index]
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            index += 1
            continue

        if not line.startswith(" "):
            section = stripped.rstrip(":")
            current_model = None
            current_group = None
            in_preload = False
            index += 1
            continue

        if section == "macros":
            m = re.match(r'^\s+"([^"]+)":\s*(.+?)\s*$', line)
            if not m:
                m = re.match(r"^\s+([A-Za-z0-9_.-]+):\s*(.+?)\s*$", line)
            if m:
                val = _parse_scalar(m.group(2))
                if isinstance(val, str):
                    macros[m.group(1)] = val
            index += 1
            continue

        if section == "hooks":
            if re.match(r"^\s+preload:\s*$", line):
                in_preload = True
                index += 1
                continue
            if in_preload:
                item = re.match(r'^\s+-\s+"([^"]+)"\s*$', line)
                if not item:
                    item = re.match(r"^\s+-\s+([A-Za-z0-9_.-]+)\s*$", line)
                if item:
                    preload.append(item.group(1))
                    index += 1
                    continue
                in_preload = False
            index += 1
            continue

        if section == "groups":
            gm = re.match(r'^  "?([A-Za-z0-9_.-]+)"?:\s*$', line)
            if gm:
                current_group = gm.group(1)
                groups[current_group] = {"members": [], "exclusive": True, "swap": True}
                index += 1
                continue
            if current_group:
                if re.match(r"^    members:\s*$", line):
                    index += 1
                    while index < len(lines):
                        mm = re.match(r'^      -\s+"?([^"\s]+)"?\s*$', lines[index])
                        if not mm:
                            if lines[index].strip() and not lines[index].strip().startswith("#"):
                                break
                            index += 1
                            continue
                        groups[current_group]["members"].append(mm.group(1))
                        index += 1
                    continue
                fm = re.match(r"^    ([a-zA-Z_]+):\s*(.*)$", line)
                if fm and fm.group(2).strip():
                    groups[current_group][fm.group(1)] = _parse_scalar(fm.group(2))
            index += 1
            continue

        if section == "models":
            mm = re.match(r'^  "([^"]+)":\s*$', line)
            if not mm:
                mm = re.match(r"^  ([A-Za-z0-9_.-]+):\s*$", line)
            if mm:
                current_model = mm.group(1)
                models[current_model] = {
                    "id": current_model,
                    "env": [],
                    "aliases": [],
                    "proxy": "",
                    "cmd": "",
                }
                index += 1
                continue
            if current_model:
                fm = re.match(r"^    ([a-zA-Z_]+):\s*(.*)$", line)
                if fm:
                    field, raw_value = fm.groups()
                    raw_stripped = raw_value.strip()
                    if field == "cmd" and raw_stripped in {"|", "|-", ">", ">-"}:
                        cmd_lines: list[str] = []
                        index += 1
                        while index < len(lines):
                            cl = lines[index]
                            if cl and not cl.startswith("      "):
                                break
                            if cl.startswith("      "):
                                cmd_lines.append(cl[6:])
                            index += 1
                        models[current_model]["cmd"] = "\n".join(cmd_lines).strip()
                        continue
                    if field == "env":
                        index += 1
                        while index < len(lines):
                            em = re.match(r'^      -\s+"(.*)"\s*$', lines[index])
                            if not em:
                                em = re.match(r"^      -\s+([^\s#]+)\s*$", lines[index])
                            if not em:
                                break
                            models[current_model]["env"].append(em.group(1))
                            index += 1
                        continue
                    if field == "aliases":
                        if raw_stripped.startswith("["):
                            parsed = _parse_scalar(raw_stripped)
                            if isinstance(parsed, list):
                                models[current_model]["aliases"].extend(str(a) for a in parsed)
                            index += 1
                            continue
                        index += 1
                        while index < len(lines):
                            am = re.match(r'^      -\s+"([^"]+)"\s*$', lines[index])
                            if not am:
                                am = re.match(r"^      -\s+([A-Za-z0-9_.:-]+)\s*$", lines[index])
                            if not am:
                                break
                            models[current_model]["aliases"].append(am.group(1))
                            index += 1
                        continue
                    if raw_stripped:
                        models[current_model][field] = _parse_scalar(raw_stripped)
            index += 1
            continue

        index += 1

    return {
        "macros": macros,
        "models": models,
        "groups": groups,
        "preload": preload,
    }


def expand_macros_canonical(text: str, macros: dict[str, str]) -> str:
    """Expand llama-swap macros without injecting host-specific root/home prefixes."""
    out = text
    for key, val in macros.items():
        out = out.replace(f"${{{key}}}", val)
    return out


def expand_macros_for_fs(text: str, macros: dict[str, str], root: Path) -> str:
    """Expand llama-swap macros into concrete filesystem paths on this host."""
    out = expand_macros_canonical(text, macros)
    out = out.replace("${env.L3MS_ROOT}", str(root))
    out = out.replace("${env.HOME}", str(Path.home()))
    return out


def normalize_signature_path(raw: str | None, root: Path | None = None) -> str | None:
    """Normalize a path for cross-host/CI signature stability.

    - Any path containing `/vendor/` becomes `vendor/<tail>`.
    - `${env.L3MS_ROOT}/<tail>` or `<root>/<tail>` becomes `<tail>`.
    - `${env.HOME}/<tail>` becomes `${HOME}/<tail>`.
    - Absolute model weight paths (e.g. `/mnt/dev/models/...`, `/home/kchauhan/models/...`)
      stay verbatim so changing weights or host-mounted model paths always changes the hash.
    """
    if not raw:
        return None
    s = raw.strip()
    if not s:
        return None
    if "/vendor/" in s:
        return "vendor/" + s.split("/vendor/", 1)[1]
    if s.startswith("vendor/"):
        return s
    if s.startswith("${env.L3MS_ROOT}/"):
        return s[len("${env.L3MS_ROOT}/") :]
    if s.startswith("${env.HOME}/"):
        return "${HOME}/" + s[len("${env.HOME}/") :]
    if root is not None:
        prefix = str(root).rstrip("/") + "/"
        if s.startswith(prefix):
            return s[len(prefix) :]
    return s


def build_name_from_binary(binary: str | None) -> str | None:
    """Match maintenance/gen-serve-schema.py and src/serve_config.rs naming."""
    if not binary:
        return None
    p = Path(binary)
    parts = p.parts
    if "vendor" in parts:
        vendor = parts[parts.index("vendor") + 1] if parts.index("vendor") + 1 < len(parts) else p.parent.name
    else:
        vendor = p.parent.name or p.name
    return vendor if p.name == "llama-server" else f"{vendor}-{p.name}"


def infer_quant(path_or_name: str | None) -> str | None:
    """Extract canonical quantization token from a weights filename or path."""
    if not path_or_name:
        return None
    name = Path(path_or_name).name
    match = _QUANT_RE.search(name)
    if not match:
        match = _QUANT_RE.search(path_or_name)
    if not match:
        return None
    return match.group(1).upper()


def format_context_label(tokens: int | None) -> str:
    if tokens is None or tokens <= 0:
        return "Custom"
    return f"{round(tokens / 1024)}k" if tokens >= 1024 else str(tokens)


def resolve_strata_config_path(
    config_raw: str,
    macros: dict[str, str],
    root: Path,
) -> tuple[Path | None, str]:
    """Locate a Strata/PolyStrata JSON config on disk.

    Prefers the live path referenced by llama-swap.yaml (typically `vendor/...`).
    Falls back to the git-tracked mirror under `maintenance/configs/strata/<name>`
    when `vendor/` is absent (such as GitHub Actions CI).
    """
    expanded = Path(expand_macros_for_fs(config_raw, macros, root))
    if expanded.is_file():
        return expanded, "vendor"
    tracked = root / "maintenance" / "configs" / "strata" / expanded.name
    if tracked.is_file():
        return tracked, "tracked-mirror"
    return None, "missing"


def _tokenize_cmd(cmd: str) -> list[str]:
    cleaned = re.sub(r"(?m)^\s*#.*\n?", "", cmd).strip()
    if not cleaned:
        return []
    try:
        return shlex.split(cleaned)
    except ValueError:
        return cleaned.split()


def _extract_inline_env_and_tokens(tokens: list[str]) -> tuple[dict[str, str], list[str]]:
    """Strip leading `env KEY=VAL ...` and `taskset -c <range>` wrappers."""
    env_map: dict[str, str] = {}
    idx = 0
    while idx < len(tokens):
        tok = tokens[idx]
        if tok == "env":
            idx += 1
            while idx < len(tokens) and "=" in tokens[idx] and not tokens[idx].startswith("-"):
                k, v = tokens[idx].split("=", 1)
                env_map[k] = v
                idx += 1
            continue
        if tok == "taskset":
            idx += 1
            if idx < len(tokens) and tokens[idx] in {"-c", "--cpu-list"}:
                idx += 2
            continue
        break
    return env_map, tokens[idx:]


def _parse_flag_map(
    args: list[str],
    root: Path,
    *,
    is_llama: bool,
) -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    """Return (weights_flags, drafter_flags, kv_context_flags) with canonical keys/values."""
    weights: dict[str, str] = {}
    drafter: dict[str, str] = {}
    kv_ctx: dict[str, str] = {}

    i = 0
    while i < len(args):
        raw_tok = str(args[i])
        tok = _LLAMA_FLAG_ALIASES.get(raw_tok, raw_tok) if is_llama else raw_tok
        if tok in _KV_CONTEXT_BOOL_FLAGS:
            kv_ctx[tok] = "true"
            i += 1
            continue
        if tok in _WEIGHT_VALUE_FLAGS and i + 1 < len(args):
            val = normalize_signature_path(str(args[i + 1]), root)
            if val is not None:
                weights[tok] = val
            i += 2
            continue
        if tok in _DRAFTER_VALUE_FLAGS and i + 1 < len(args):
            raw_val = str(args[i + 1])
            val = normalize_signature_path(raw_val, root) if tok in _DRAFTER_PATH_FLAGS else raw_val
            if val is not None:
                drafter[tok] = val
            i += 2
            continue
        if tok in _KV_CONTEXT_VALUE_FLAGS and i + 1 < len(args):
            kv_ctx[tok] = str(args[i + 1])
            i += 2
            continue
        i += 1

    return weights, drafter, kv_ctx


def canonical_contract_json(contract: dict[str, Any]) -> str:
    """Serialize a profile contract deterministically (shared with Rust)."""
    return json.dumps(contract, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def compute_signature(contract: dict[str, Any]) -> str:
    """Compute canonical `sha256:<64-hex>` signature for a resolved profile contract."""
    digest = hashlib.sha256(canonical_contract_json(contract).encode("utf-8")).hexdigest()
    return f"sha256:{digest}"


def resolve_profile(
    profile_id: str,
    model: dict[str, Any],
    macros: dict[str, str],
    preloaded: list[str] | set[str],
    root: Path = ROOT,
) -> dict[str, Any]:
    """Resolve one llama-swap model entry into its canonical contract + signature + runtime info."""
    raw_cmd = model.get("cmd", "")
    canon_cmd = expand_macros_canonical(raw_cmd, macros)
    tokens = _tokenize_cmd(canon_cmd)
    inline_env, cmd_tokens = _extract_inline_env_and_tokens(tokens)

    effective_env: dict[str, str] = {}
    for entry in model.get("env", []):
        if "=" in entry:
            k, v = entry.split("=", 1)
            effective_env[k] = v
    effective_env.update(inline_env)

    # Identify engine kind, binary, and optional Strata/PolyStrata JSON config.
    engine_kind = "other"
    engine_binary: str | None = None
    engine_id: str | None = None
    config_canon: str | None = None
    config_path: Path | None = None
    config_source: str | None = None
    raw_cfg: dict[str, Any] | None = None

    exe_path_host: str | None = None
    cwd_host: str | None = None
    lib_dirs_host: list[str] = []
    runtime_args: list[str] = []

    is_strata_cmd = "--engine" in cmd_tokens and (
        cmd_tokens.index("--engine") + 1 < len(cmd_tokens)
        and cmd_tokens[cmd_tokens.index("--engine") + 1] == "strata"
    )

    weights_flags: dict[str, str] = {}
    drafter_flags: dict[str, str] = {}
    kv_ctx_flags: dict[str, str] = {}

    if is_strata_cmd:
        cfg_idx = cmd_tokens.index("--config") if "--config" in cmd_tokens else -1
        if cfg_idx != -1 and cfg_idx + 1 < len(cmd_tokens):
            raw_cfg_token = cmd_tokens[cfg_idx + 1]
            config_canon = normalize_signature_path(raw_cfg_token, root)
            config_path, config_source = resolve_strata_config_path(raw_cfg_token, macros, root)
            if config_path is not None:
                raw_cfg = json.loads(config_path.read_text(encoding="utf-8"))
        if raw_cfg is not None:
            exe_path_host = raw_cfg.get("exe")
            cwd_host = raw_cfg.get("cwd")
            lib_dirs_host = [str(d) for d in raw_cfg.get("lib_dirs", [])]
            runtime_args = [str(a) for a in raw_cfg.get("args", [])]
            engine_binary = normalize_signature_path(exe_path_host, root)
            engine_id = build_name_from_binary(engine_binary)
            if engine_binary and Path(engine_binary).name == "strata-poly":
                engine_kind = "polystrata"
            else:
                engine_kind = "strata"
            for k, v in (raw_cfg.get("env") or {}).items():
                effective_env[str(k)] = str(v)
            weights_flags, drafter_flags, kv_ctx_flags = _parse_flag_map(
                runtime_args, root, is_llama=False
            )
            vision = raw_cfg.get("vision")
            if isinstance(vision, dict) and vision.get("mmproj"):
                mmproj_norm = normalize_signature_path(str(vision["mmproj"]), root)
                if mmproj_norm:
                    weights_flags["--mmproj"] = mmproj_norm
        else:
            engine_kind = "polystrata" if "polystrata" in raw_cmd.lower() else "strata"
            server_tok = next((t for t in cmd_tokens if t.endswith("server.py")), None)
            engine_binary = normalize_signature_path(server_tok, root)
            engine_id = build_name_from_binary(engine_binary) if engine_binary else engine_kind
    else:
        server_idx = next(
            (i for i, t in enumerate(cmd_tokens) if Path(t).name == "llama-server"),
            None,
        )
        if server_idx is not None:
            engine_kind = "llama.cpp"
            exe_path_host = expand_macros_for_fs(cmd_tokens[server_idx], macros, root)
            engine_binary = normalize_signature_path(cmd_tokens[server_idx], root)
            engine_id = build_name_from_binary(engine_binary)
            runtime_args = cmd_tokens[server_idx + 1 :]
            weights_flags, drafter_flags, kv_ctx_flags = _parse_flag_map(
                runtime_args, root, is_llama=True
            )
        elif cmd_tokens:
            first_bin = Path(cmd_tokens[0]).name
            engine_binary = normalize_signature_path(cmd_tokens[0], root)
            if "audiocpp" in first_bin:
                engine_kind = "audiocpp"
                engine_id = build_name_from_binary(engine_binary)
            elif "ace-server" in first_bin:
                engine_kind = "acestep"
                engine_id = build_name_from_binary(engine_binary)
            elif "ComfyUI" in canon_cmd:
                engine_kind = "comfyui"
                engine_id = "ComfyUI"
            elif first_bin == "speech":
                engine_kind = "speech.cpp"
                engine_id = "speech.cpp"
            else:
                engine_kind = "other"
                engine_id = first_bin
            runtime_args = cmd_tokens[1:]
            weights_flags, drafter_flags, kv_ctx_flags = _parse_flag_map(
                runtime_args, root, is_llama=False
            )
            if "--config" in cmd_tokens:
                ci = cmd_tokens.index("--config")
                if ci + 1 < len(cmd_tokens):
                    config_canon = normalize_signature_path(cmd_tokens[ci + 1], root)

    # Assemble structured weights section.
    primary_weight = (
        weights_flags.get("--native")
        or weights_flags.get("--model")
        or weights_flags.get("--models")
    )
    if primary_weight is None and engine_kind == "speech.cpp" and len(runtime_args) >= 2 and runtime_args[0] == "serve":
        primary_weight = normalize_signature_path(runtime_args[1], root)
    ple_weight = (
        weights_flags.get("--ple-gguf")
        or weights_flags.get("--ple")
        or weights_flags.get("--ple-model")
    )
    pack_path = weights_flags.get("--pack")
    mmproj_path = weights_flags.get("--mmproj")
    loop_adapter = weights_flags.get("--loop-adapter")

    weights_obj = {
        "primary": primary_weight,
        "quant": infer_quant(primary_weight),
        "ple": ple_weight,
        "pack": pack_path,
        "mmproj": mmproj_path,
        "loop_adapter": loop_adapter,
    }

    # Assemble structured drafter section.
    drafter_model = (
        drafter_flags.get("--draft-model")
        or drafter_flags.get("--spec-draft-model")
        or drafter_flags.get("--mtp")
    )
    if "--draft" in drafter_flags:
        drafter_kind = drafter_flags["--draft"]
    elif raw_cfg and isinstance(raw_cfg.get("drafting"), str) and raw_cfg["drafting"]:
        drafter_kind = raw_cfg["drafting"]
    elif "--spec-type" in drafter_flags:
        drafter_kind = drafter_flags["--spec-type"]
    elif "--mtp" in drafter_flags:
        drafter_kind = "mtp"
    elif "--draft-model" in drafter_flags:
        drafter_kind = "dflash2" if "dflash" in drafter_flags["--draft-model"].lower() else "draft-model"
    elif "--lookup" in drafter_flags or "--window" in drafter_flags:
        drafter_kind = "lookup"
    else:
        drafter_kind = "none"

    drafter_obj = {
        "kind": drafter_kind,
        "model": drafter_model,
        "flags": dict(sorted(drafter_flags.items())),
    }

    # Assemble structured KV / context section.
    ctx_str = kv_ctx_flags.get("--max-context") or kv_ctx_flags.get("--ctx-size")
    context_tokens = int(ctx_str) if ctx_str and ctx_str.isdigit() else None
    kv_type: str | None = None
    if "--kv" in kv_ctx_flags:
        kv_type = kv_ctx_flags["--kv"]
    elif "--cache-type-k" in kv_ctx_flags or "--cache-type-v" in kv_ctx_flags:
        ctk = kv_ctx_flags.get("--cache-type-k", "f16")
        ctv = kv_ctx_flags.get("--cache-type-v", "f16")
        kv_type = ctk if ctk == ctv else f"k:{ctk},v:{ctv}"

    kv_context_obj = {
        "context_tokens": context_tokens,
        "kv_type": kv_type,
        "flags": dict(sorted(kv_ctx_flags.items())),
    }

    contract = {
        "schema_version": CONTRACT_SCHEMA_VERSION,
        "id": profile_id,
        "engine": {
            "kind": engine_kind,
            "id": engine_id,
            "binary": engine_binary,
            "config": config_canon,
        },
        "weights": weights_obj,
        "drafter": drafter_obj,
        "kv_context": kv_context_obj,
        "env": dict(sorted(effective_env.items())),
        "preload": profile_id in preloaded,
    }

    return {
        "contract": contract,
        "signature": compute_signature(contract),
        "runtime": {
            "config_path": str(config_path) if config_path else None,
            "config_source": config_source,
            "exe_path": exe_path_host,
            "cwd": cwd_host,
            "lib_dirs": lib_dirs_host,
            "args": runtime_args,
            "raw_config": raw_cfg,
            "unlisted": bool(model.get("unlisted", False)),
            "disabled": bool(model.get("disabled", False)),
            "aliases": list(model.get("aliases", [])),
            "context_label": format_context_label(context_tokens),
        },
    }


def resolve_all_profiles(
    root: Path = ROOT,
    *,
    yaml_text: str | None = None,
) -> dict[str, Any]:
    """Parse llama-swap.yaml and resolve every declared profile."""
    text = yaml_text if yaml_text is not None else (root / "llama-swap.yaml").read_text(encoding="utf-8")
    parsed = parse_llama_swap_yaml(text)
    macros = parsed["macros"]
    models = parsed["models"]
    groups = parsed["groups"]
    preload = parsed["preload"]

    profiles = {
        profile_id: resolve_profile(profile_id, model, macros, preload, root=root)
        for profile_id, model in models.items()
    }
    return {
        "macros": macros,
        "models": models,
        "groups": groups,
        "preload": preload,
        "profiles": profiles,
    }


def format_contract_summary(resolved: dict[str, Any]) -> str:
    """Compact one-line human description for error messages and logs."""
    c = resolved["contract"]
    env_str = ",".join(f"{k}={v}" for k, v in c["env"].items()) or "none"
    return (
        f"engine={c['engine']['id']}({c['engine']['kind']}) "
        f"quant={c['weights']['quant']} "
        f"drafter={c['drafter']['kind']} "
        f"kv={c['kv_context']['kv_type'] or 'default'}@{resolved['runtime']['context_label']} "
        f"preload={c['preload']} "
        f"env=[{env_str}] "
        f"sig={resolved['signature']}"
    )


def _resolve_binary_path(profile: dict[str, Any], root: Path) -> Path | None:
    """Locate the resolved engine binary on disk when available."""
    runtime_exe = profile.get("runtime", {}).get("exe_path")
    contract_bin = profile.get("contract", {}).get("engine", {}).get("binary")
    candidates: list[Path] = []
    if isinstance(runtime_exe, str) and runtime_exe.strip():
        p = Path(runtime_exe.strip())
        candidates.append(p if p.is_absolute() else root / p)
    if isinstance(contract_bin, str) and contract_bin.strip():
        p = Path(contract_bin.strip())
        candidates.append(p if p.is_absolute() else root / p)
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


def _sha256_file(path: Path) -> str | None:
    """Compute sha256:<hex> of a file on disk without loading it all into RAM."""
    try:
        h = hashlib.sha256()
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                h.update(chunk)
        return f"sha256:{h.hexdigest()}"
    except OSError:
        return None


def _find_vendor_checkout(
    profile: dict[str, Any],
    root: Path,
    binary_path: Path | None,
) -> Path | None:
    """Locate `vendor/<checkout>` directory for BUILD.json / git describe lookup."""
    candidates: list[Path] = []
    if binary_path is not None:
        parts = binary_path.parts
        if "vendor" in parts:
            idx = parts.index("vendor")
            if idx + 1 < len(parts):
                candidates.append(Path(*parts[: idx + 2]))
    for raw in (
        profile.get("contract", {}).get("engine", {}).get("binary"),
        profile.get("runtime", {}).get("exe_path"),
    ):
        if isinstance(raw, str) and raw.strip():
            if raw.startswith("vendor/"):
                sub = raw.split("/", 2)[1]
                if sub:
                    candidates.append(root / "vendor" / sub)
            elif "/vendor/" in raw:
                tail = raw.split("/vendor/", 1)[1]
                sub = tail.split("/", 1)[0]
                if sub:
                    candidates.append(root / "vendor" / sub)
    for cand in candidates:
        if cand.is_dir():
            return cand
    return None


def _detect_engine_build(
    profile: dict[str, Any],
    root: Path,
    binary_path: Path | None,
) -> str | None:
    """Read engine build from BUILD.json or checkout git describe (best-effort)."""
    checkout = _find_vendor_checkout(profile, root, binary_path)
    build_json_dirs: list[Path] = []
    if binary_path is not None:
        build_json_dirs.append(binary_path.parent)
    if checkout is not None and checkout not in build_json_dirs:
        build_json_dirs.append(checkout)
    for folder in build_json_dirs:
        bj = folder / "BUILD.json"
        if bj.is_file():
            try:
                data = json.loads(bj.read_text(encoding="utf-8"))
                ver = data.get("version")
                if isinstance(ver, str) and ver.strip():
                    return ver.strip()
            except (OSError, json.JSONDecodeError):
                pass
    if checkout is not None and (checkout / ".git").exists():
        try:
            proc = subprocess.run(
                ["git", "-C", str(checkout), "describe", "--tags", "--always"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return proc.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    return None


def _collect_hardware_info() -> dict[str, Any]:
    """Best-effort lightweight hardware snapshot; never fails offline or in CI."""
    gpu: str | None = None
    try:
        proc = subprocess.run(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=2,
        )
        if proc.returncode == 0:
            for line in proc.stdout.splitlines():
                if line.strip():
                    gpu = line.strip()
                    break
    except (OSError, subprocess.SubprocessError):
        pass

    cpu_governor: str | None = None
    gov_path = Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor")
    try:
        if gov_path.is_file():
            val = gov_path.read_text(encoding="utf-8").strip()
            if val:
                cpu_governor = val
    except OSError:
        pass

    mem_total_mib: int | None = None
    meminfo_path = Path("/proc/meminfo")
    try:
        if meminfo_path.is_file():
            for line in meminfo_path.read_text(encoding="utf-8").splitlines():
                if line.startswith("MemTotal:"):
                    parts = line.split()
                    if len(parts) >= 2 and parts[1].isdigit():
                        mem_total_mib = int(parts[1]) // 1024
                    break
    except OSError:
        pass

    return {
        "gpu": gpu,
        "cpu_governor": cpu_governor,
        "mem_total_mib": mem_total_mib,
    }


def build_experiment_fingerprint(
    profile: dict[str, Any],
    root: Path = ROOT,
    *,
    engine_build: str | None = None,
    hardware: dict[str, Any] | None = None,
    method: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a canonical experiment fingerprint derived from a resolved profile."""
    contract = profile["contract"]
    binary_path = _resolve_binary_path(profile, root)
    resolved_engine_build = (
        engine_build.strip()
        if isinstance(engine_build, str) and engine_build.strip()
        else _detect_engine_build(profile, root, binary_path)
    )
    binary_sha256 = _sha256_file(binary_path) if binary_path is not None else None
    hw = dict(hardware) if hardware is not None else _collect_hardware_info()
    method_meta = dict(method) if method is not None else None
    return {
        "schema_version": FINGERPRINT_SCHEMA_VERSION,
        "profile_signature": profile["signature"],
        "engine_build": resolved_engine_build,
        "engine_binary_sha256": binary_sha256,
        "weights": copy.deepcopy(contract["weights"]),
        "drafter": copy.deepcopy(contract["drafter"]),
        "kv_context": copy.deepcopy(contract["kv_context"]),
        "env": dict(contract["env"]),
        "hardware": hw,
        "method": method_meta,
    }


def _emit_shell(profile: dict[str, Any]) -> str:
    """Emit shell-safe variable assignments for bash consumers (e.g. bench-models/*.sh)."""
    c = profile["contract"]
    r = profile["runtime"]
    pairs = {
        "RESOLVED_PROFILE_ID": c["id"],
        "RESOLVED_SIGNATURE": profile["signature"],
        "RESOLVED_ENGINE_KIND": c["engine"]["kind"] or "",
        "RESOLVED_ENGINE_ID": c["engine"]["id"] or "",
        "RESOLVED_ENGINE_BINARY": c["engine"]["binary"] or "",
        "RESOLVED_CONFIG_CANON": c["engine"]["config"] or "",
        "RESOLVED_CONFIG_PATH": r["config_path"] or "",
        "RESOLVED_CONFIG_SOURCE": r["config_source"] or "",
        "RESOLVED_EXE_PATH": r["exe_path"] or "",
        "RESOLVED_CWD": r["cwd"] or "",
        "RESOLVED_LIB_DIRS": ":".join(r["lib_dirs"]),
        "RESOLVED_QUANT": c["weights"]["quant"] or "",
        "RESOLVED_WEIGHTS_PRIMARY": c["weights"]["primary"] or "",
        "RESOLVED_WEIGHTS_PLE": c["weights"]["ple"] or "",
        "RESOLVED_DRAFTER_KIND": c["drafter"]["kind"] or "",
        "RESOLVED_DRAFTER_MODEL": c["drafter"]["model"] or "",
        "RESOLVED_KV_TYPE": c["kv_context"]["kv_type"] or "",
        "RESOLVED_CONTEXT_TOKENS": str(c["kv_context"]["context_tokens"] or ""),
        "RESOLVED_PRELOAD": "1" if c["preload"] else "0",
    }
    lines = [f"{k}={shlex.quote(v)}" for k, v in pairs.items()]
    lines.append(
        "RESOLVED_ENV=("
        + " ".join(shlex.quote(f"{k}={v}") for k, v in c["env"].items())
        + ")"
    )
    lines.append(
        "RESOLVED_ARGS=("
        + " ".join(shlex.quote(a) for a in r["args"])
        + ")"
    )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Resolve L3MS profiles from llama-swap.yaml")
    parser.add_argument("--root", type=Path, default=ROOT, help="Repository root")
    parser.add_argument("--profile", help="Resolve a single profile ID (or alias)")
    parser.add_argument(
        "--format",
        choices=("json", "shell", "signature", "summary", "fingerprint"),
        default="json",
    )
    args = parser.parse_args()

    resolved_all = resolve_all_profiles(root=args.root)
    profiles = resolved_all["profiles"]

    if args.profile:
        target_id = args.profile
        if target_id not in profiles:
            alias_match = next(
                (pid for pid, p in profiles.items() if target_id in p["runtime"]["aliases"]),
                None,
            )
            if alias_match is None:
                print(f"ERROR: unknown profile {args.profile!r}", file=sys.stderr)
                return 1
            target_id = alias_match
        profile = profiles[target_id]
        if args.format == "signature":
            print(profile["signature"])
        elif args.format == "summary":
            print(format_contract_summary(profile))
        elif args.format == "shell":
            print(_emit_shell(profile))
        elif args.format == "fingerprint":
            print(json.dumps(build_experiment_fingerprint(profile, root=args.root), indent=2))
        else:
            out = {
                "signature": profile["signature"],
                "contract": profile["contract"],
                "runtime": {k: v for k, v in profile["runtime"].items() if k != "raw_config"},
            }
            print(json.dumps(out, indent=2))
        return 0

    if args.format == "summary":
        for pid, profile in profiles.items():
            print(f"{pid:42s} {format_contract_summary(profile)}")
        return 0
    if args.format == "signature":
        for pid, profile in profiles.items():
            print(f"{pid}\t{profile['signature']}")
        return 0
    if args.format == "shell":
        print("ERROR: --format shell requires --profile <id>", file=sys.stderr)
        return 2
    if args.format == "fingerprint":
        out = {
            pid: build_experiment_fingerprint(p, root=args.root)
            for pid, p in profiles.items()
        }
        print(json.dumps(out, indent=2))
        return 0

    out = {
        pid: {
            "signature": p["signature"],
            "contract": p["contract"],
            "runtime": {k: v for k, v in p["runtime"].items() if k != "raw_config"},
        }
        for pid, p in profiles.items()
    }
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
