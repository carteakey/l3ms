#!/usr/bin/env python3
"""Generate the public dashboard payload from llama-swap configuration."""

from __future__ import annotations

import argparse
import difflib
import importlib.util
import json
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "llama-swap.yaml"
META = ROOT / "docs" / "dashboard-meta.json"
ENGINES_META = ROOT / "docs" / "engines-meta.json"
COMMUNITY_RUNS = ROOT / "docs" / "community-runs.json"
MEDIA_MANIFEST = ROOT / "media-runtimes.json"
DECISION_MANIFEST = ROOT / "decision-runtimes.json"
STACK_META = ROOT / "docs" / "stack-meta.json"
OUTPUT = ROOT / "docs" / "generated-models.js"
SOURCE_BASE = "https://github.com/carteakey/l3ms/blob/main/"


def _load_profile_resolver():
    resolver_path = ROOT / "maintenance" / "profile_resolver.py"
    spec = importlib.util.spec_from_file_location("profile_resolver", resolver_path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


profile_resolver = _load_profile_resolver()

EVIDENCE_FIELDS = (
    "pp",
    "tg",
    "testedContext",
    "cacheState",
    "draftAcceptance",
    "llamaCppCommit",
    "benchmarkCommand",
)

ALLOWED_STACK_META_KEYS = {
    "guide",
    "experiment",
    "modes",
    "tier",
    "role",
    "vramGb",
    "ramGb",
}

STRATA_PATH_FLAGS = {
    "--pack": "/path/to/strata-pack",
    "--native": "/path/to/model.gguf",
    "--native-dense-gguf": "/path/to/model.gguf",
    "--ple-gguf": "/path/to/ple-q8.gguf",
    "--expert-profile": "/path/to/expert-profile.bin",
    "--mtp": "/path/to/mtp-draft-dir",
    "--mtp-draft-vocab": "/path/to/draft-vocab.bin",
    "--model": "/path/to/model.gguf",
    "--draft-model": "/path/to/draft-model.gguf",
    "--mmproj": "/path/to/mmproj.gguf",
    "--loop-adapter": "/path/to/loop-adapter.safetensors",
}


def parse_scalar(value: str):
    return profile_resolver._parse_scalar(value)


def parse_macros(text: str) -> dict[str, str]:
    return profile_resolver.parse_llama_swap_yaml(text)["macros"]


def parse_preload(text: str) -> list[str]:
    return profile_resolver.parse_llama_swap_yaml(text)["preload"]


def parse_groups(text: str) -> dict[str, dict]:
    return profile_resolver.parse_llama_swap_yaml(text)["groups"]


def parse_models(text: str) -> dict[str, dict]:
    return profile_resolver.parse_llama_swap_yaml(text)["models"]


def context_from_command(command: str) -> str:
    match = re.search(r"(?:--ctx-size|-c|--max-context)\s+(\d+)", command)
    if not match:
        return "Custom"
    size = int(match.group(1))
    return f"{round(size / 1024)}k" if size >= 1024 else str(size)


def benchmark_command(path_value: str | None) -> str | None:
    if not path_value:
        return None
    if Path(path_value).name.startswith("run-"):
        return None
    if path_value.endswith(".py"):
        return f"python3 {path_value}"
    if path_value.endswith(".sh"):
        return f"bash {path_value}"
    return path_value or None


def profile_evidence(display: dict) -> dict:
    evidence = {
        "scope": "local",
        "pp": display.get("pp"),
        "tg": display["tps"],
        "testedContext": display.get("testedContext"),
        "cacheState": display.get("cacheState"),
        "draftAcceptance": display.get("draftAcceptance"),
        "llamaCppCommit": display.get("llamaCppCommit"),
        "benchmarkCommand": display.get(
            "benchmarkCommand", benchmark_command(display.get("benchmark"))
        ),
    }
    missing = [field for field in EVIDENCE_FIELDS if field not in evidence]
    if missing:
        raise SystemExit(f"Profile evidence is missing fields: {missing}")
    return evidence


def validate_community_runs(data: dict) -> list[dict]:
    runs = data.get("runs")
    if not isinstance(runs, list):
        raise SystemExit("community-runs.json must contain a runs array")

    required = {
        "id",
        "submittedAt",
        "sourceUrl",
        "hardware",
        "software",
        "model",
        "benchmark",
        "metrics",
    }
    seen_ids = set()
    for index, run in enumerate(runs):
        if not isinstance(run, dict):
            raise SystemExit(f"Community run {index} must be an object")
        missing = sorted(required - set(run))
        if missing:
            raise SystemExit(f"Community run {index} is missing: {', '.join(missing)}")
        if run["id"] in seen_ids:
            raise SystemExit(f"Duplicate community run id: {run['id']}")
        seen_ids.add(run["id"])
        if not str(run["sourceUrl"]).startswith("https://"):
            raise SystemExit(f"Community run {run['id']} needs an HTTPS sourceUrl")
        if run["benchmark"].get("command") in {None, ""}:
            raise SystemExit(f"Community run {run['id']} needs an exact benchmark command")
        if run["software"].get("llamaCppCommit") in {None, ""}:
            raise SystemExit(f"Community run {run['id']} needs a llama.cpp commit")
        if run["metrics"].get("tg") is None:
            raise SystemExit(f"Community run {run['id']} needs a TG result")
    return runs


def detect_recipe_kind(model: dict) -> str:
    cmd = model.get("cmd", "")
    if "--engine strata" in cmd:
        if "polystrata" in cmd.lower():
            return "polystrata"
        return "strata"
    return "llama.cpp"


def recipe_label_for(kind: str) -> str:
    if kind in {"strata", "polystrata"}:
        return "Portable Strata / PolyStrata Recipe"
    return "Portable llama.cpp command"


def drafter_name(kind: str) -> str:
    """The Glimmer engine takes a file in --draft where the others take a kind; never publish its path."""
    if "/" not in kind:
        return kind
    return "dflash2" if "dflash" in kind.lower() else "draft-model"


def _sanitize_path_value(value: str, fallback: str = "/path/to/asset") -> str:
    if any(marker in value for marker in ("/home/", "/mnt/", "/opt/", ".ts.net", "/root/")):
        return fallback
    return value


def sanitize_strata_config(raw: dict, kind: str = "strata") -> dict:
    """Return a public-safe, host-path-free excerpt of a Strata/PolyStrata JSON config."""
    norm_exe = profile_resolver.normalize_signature_path(raw.get("exe"))
    if norm_exe and norm_exe.startswith("vendor/"):
        exe_default = f"./{norm_exe}"
    else:
        exe_default = (
            "./vendor/polystrata-lean/build/strata-poly"
            if kind == "polystrata"
            else "./vendor/polystrata-lean/build/strata"
        )
    raw_args = raw.get("args", [])
    clean_args: list[str] = []
    idx = 0
    while idx < len(raw_args):
        token = str(raw_args[idx])
        clean_args.append(token)
        if token in STRATA_PATH_FLAGS and idx + 1 < len(raw_args):
            clean_args.append(STRATA_PATH_FLAGS[token])
            idx += 2
            continue
        idx += 1
    clean_args = [
        _sanitize_path_value(arg, "/path/to/file") if arg not in STRATA_PATH_FLAGS else arg
        for arg in clean_args
    ]

    excerpt: dict = {
        "exe": exe_default,
        "args": clean_args,
    }
    if isinstance(raw.get("env"), dict) and raw["env"]:
        excerpt["env"] = dict(raw["env"])
    if isinstance(raw.get("sampling"), dict) and raw["sampling"]:
        excerpt["sampling"] = dict(raw["sampling"])
    if isinstance(raw.get("vision"), dict):
        v = raw["vision"]
        clean_vision: dict = {
            "exe": "./build-vision/bin/strata-vision" if kind == "polystrata" else "./vendor/strata/engine/strata-vision",
            "mmproj": "/path/to/mmproj-F16.gguf",
            "model": "/path/to/model.gguf",
        }
        for key in ("gpu", "threads", "max_tokens"):
            if key in v:
                clean_vision[key] = v[key]
        excerpt["vision"] = clean_vision
    for key in (
        "fit_max_tokens",
        "reasoning_loop_recovery",
        "reasoning_close_retry",
        "reasoning_budget_tokens",
        "repeat_stop_tokens",
    ):
        if key in raw:
            excerpt[key] = raw[key]
    return excerpt


def portable_command(model: dict) -> str:
    command = model.get("cmd", "")
    command = re.sub(r"(?m)^\s*#.*\n?", "", command).strip()
    replacements = {
        "${cpu_range}": '"$CPU_RANGE"',
        "${ecores}": '"$ECORES"',
        "${llama_server}": '"$LLAMA_SERVER"',
        "${ik_server}": '"$IK_LLAMA_SERVER"',
        "${qwen_mtp_server}": '"$QWEN_MTP_SERVER"',
        "${sarvam_server}": '"$SARVAM_SERVER"',
        "${PORT}": '"$PORT"',
        "${inference_port}": '"$PORT"',
        "${chat_template}": '"$CHAT_TEMPLATE_PATH"',
    }
    for source, target in replacements.items():
        command = command.replace(source, target)

    command = re.sub(r"(?m)(\s-m\s+)\S+", r'\1"$MODEL_PATH"', command, count=1)
    command = re.sub(r"(?m)(--model\s+)\S+", r'\1"$MODEL_PATH"', command, count=1)
    command = re.sub(r"(?m)(--ckpt\s+)\S+", r'\1"$MODEL_PATH"', command, count=1)
    command = re.sub(r"(?m)(--spec-draft-model\s+)\S+", r'\1"$DRAFT_MODEL_PATH"', command)
    command = re.sub(r"(?m)(--mmproj\s+)\S+", r'\1"$MMPROJ_PATH"', command)
    command = re.sub(r"(?m)(--ple\s+)\S+", r'\1"$PLE_MODEL_PATH"', command)
    command = re.sub(r"(?m)(--config\s+)/(?:home|mnt)/\S+", r'\1"$ENGINE_CONFIG"', command)
    command = command.replace("--host 0.0.0.0", "--host 127.0.0.1")

    # New engine macros must not leak into shell snippets as unset lowercase
    # router variables. Require operator-supplied paths, not inferred binaries.
    extra_variables = set()
    if "${env.L3MS_ROOT}" in command:
        command = command.replace("${env.L3MS_ROOT}", "${L3MS_ROOT}")
        extra_variables.add("L3MS_ROOT")
    if "${env.HOME}" in command:
        command = command.replace("${env.HOME}", "${HOME}")

    def portable_macro(match):
        name = match.group(1)
        if name in {"L3MS_ROOT", "HOME"}:
            return match.group(0)
        variable = name.upper()
        extra_variables.add(variable)
        return f'"${variable}"'

    command = re.sub(r"\$\{([A-Za-z_][A-Za-z_0-9]*)\}", portable_macro, command)

    lines = [line.strip() for line in command.splitlines() if line.strip()]
    shell_command = " \\\n  ".join(lines)
    preamble = []
    if "$MODEL_PATH" in shell_command or "--engine strata" not in shell_command:
        preamble.append('MODEL_PATH="/path/to/model.gguf"')
    if "$CPU_RANGE" in shell_command or "--engine strata" not in shell_command:
        preamble.append('CPU_RANGE="${CPU_RANGE:-0-11}"')
    if "$ECORES" in shell_command:
        preamble.append('ECORES="${ECORES:-12-15}"')
    preamble.append('PORT="${PORT:-8080}"')
    preamble.extend(
        f'{variable}="/path/to/{variable.lower()}"'
        for variable in sorted(extra_variables)
    )
    if "$LLAMA_SERVER" in shell_command:
        preamble.append('LLAMA_SERVER="${LLAMA_SERVER:-./vendor/llama.cpp/build/bin/llama-server}"')
    if "$IK_LLAMA_SERVER" in shell_command:
        preamble.append('IK_LLAMA_SERVER="${IK_LLAMA_SERVER:-./vendor/ik_llama.cpp/build/bin/llama-server}"')
    if "$QWEN_MTP_SERVER" in shell_command:
        preamble.append('QWEN_MTP_SERVER="${QWEN_MTP_SERVER:-./vendor/llama.cpp/build/bin/llama-server}"')
    if "$SARVAM_SERVER" in shell_command:
        preamble.append('SARVAM_SERVER="${SARVAM_SERVER:-./vendor/llama.cpp-pr-test-20275/build/bin/llama-server}"')
    if "$DRAFT_MODEL_PATH" in shell_command:
        preamble.append('DRAFT_MODEL_PATH="/path/to/draft-model.gguf"')
    if "$MMPROJ_PATH" in shell_command:
        preamble.append('MMPROJ_PATH="/path/to/mmproj.gguf"')
    if "$PLE_MODEL_PATH" in shell_command:
        preamble.append('PLE_MODEL_PATH="/path/to/ple-q8.gguf"')
    if "$CHAT_TEMPLATE_PATH" in shell_command:
        preamble.append('CHAT_TEMPLATE_PATH="./chat-template.jinja"')
    for env_value in model.get("env", []):
        preamble.append(f"export {env_value}")
    return "\n".join(preamble) + "\n\n" + shell_command


def portable_recipe(
    model: dict,
    macros: dict[str, str] | None = None,
    root: Path = ROOT,
    raw_cfg: dict | None = None,
) -> tuple[str, str, str, dict | None]:
    """Return (recipe_kind, recipe_label, command_text, engine_config_excerpt)."""
    kind = detect_recipe_kind(model)
    label = recipe_label_for(kind)
    base_command = portable_command(model)
    if kind not in {"strata", "polystrata"}:
        return kind, label, base_command, None

    config_excerpt = None
    if raw_cfg is not None:
        config_excerpt = sanitize_strata_config(raw_cfg, kind=kind)
    else:
        cmd_raw = model.get("cmd", "")
        config_match = re.search(r"--config\s+\$\{([A-Za-z_][A-Za-z_0-9]*)\}", cmd_raw)
        if config_match and macros:
            macro_name = config_match.group(1)
            macro_val = macros.get(macro_name, "")
            if macro_val:
                config_path, _source = profile_resolver.resolve_strata_config_path(
                    macro_val, macros, root
                )
                if config_path is not None:
                    try:
                        loaded = json.loads(config_path.read_text(encoding="utf-8"))
                        config_excerpt = sanitize_strata_config(loaded, kind=kind)
                    except (OSError, json.JSONDecodeError):
                        config_excerpt = None

    if not config_excerpt:
        return kind, label, base_command, None

    env_lines = [
        f"export {k}={json.dumps(str(v))}"
        for k, v in sorted(config_excerpt.get("env", {}).items())
    ]
    parts = []
    if env_lines:
        parts.append("# Active engine runtime switches\n" + "\n".join(env_lines))
    parts.append("# Launch server\n" + base_command)
    parts.append(
        "# Portable engine JSON config excerpt\n"
        + json.dumps(config_excerpt, indent=2)
    )
    return kind, label, "\n\n".join(parts), config_excerpt


def public_doc_url(relative: str, root: Path = ROOT) -> str:
    if not isinstance(relative, str) or not relative:
        raise SystemExit("Stack guide/evidence path must be a non-empty string")
    path = Path(relative)
    if path.is_absolute() or ".." in path.parts or path.suffix != ".md":
        raise SystemExit(f"Unsafe stack guide/evidence path: {relative}")
    if not (root / path).is_file():
        raise SystemExit(f"Stack guide/evidence does not exist: {relative}")
    return SOURCE_BASE + path.as_posix()


def benchmark_source_url(relative: str | None, profile_id: str, root: Path = ROOT) -> str:
    if not isinstance(relative, str) or not relative:
        raise SystemExit(f"Measured dashboard model {profile_id!r} needs a benchmark evidence path")
    path = Path(relative)
    if path.is_absolute() or ".." in path.parts:
        raise SystemExit(f"Unsafe benchmark path for {profile_id!r}: {relative}")
    if not (root / path).is_file():
        raise SystemExit(
            f"Benchmark evidence for {profile_id!r} does not exist in repo: {relative}"
        )
    return SOURCE_BASE + path.as_posix()


def profile_source_url(manifest: Path, profile_id: str, root: Path = ROOT) -> str:
    marker = f'"id": {json.dumps(profile_id)}'
    lines = manifest.read_text().splitlines()
    matches = [number for number, line in enumerate(lines, 1) if marker in line]
    if len(matches) != 1:
        raise SystemExit(f"Expected one {profile_id} source line in {manifest}")
    return SOURCE_BASE + manifest.relative_to(root).as_posix() + f"#L{matches[0]}"


def checked_stack_metadata(profiles: list[dict], metadata: dict, lane: str, root: Path = ROOT) -> None:
    ids = [profile.get("id") for profile in profiles]
    if any(not isinstance(profile_id, str) or not profile_id for profile_id in ids):
        raise SystemExit(f"{lane} manifest has an empty/invalid profile ID")
    if len(ids) != len(set(ids)):
        raise SystemExit(f"{lane} manifest has duplicate profile IDs")
    if set(ids) != set(metadata):
        missing = sorted(set(ids) - set(metadata))
        stale = sorted(set(metadata) - set(ids))
        raise SystemExit(
            f"{lane} display metadata mismatch; missing={missing or 'none'}, "
            f"stale={stale or 'none'}"
        )
    for profile_id, display in metadata.items():
        if not isinstance(display, dict) or set(display) - ALLOWED_STACK_META_KEYS:
            raise SystemExit(f"Invalid {lane} display metadata for {profile_id}")
        public_doc_url(display.get("guide"), root=root)
        if display.get("experiment") is not None:
            public_doc_url(display["experiment"], root=root)
        if "modes" in display and (
            lane != "media"
            or not isinstance(display["modes"], list)
            or not all(isinstance(mode, str) and mode for mode in display["modes"])
        ):
            raise SystemExit(f"Invalid {lane} modes for {profile_id}")


def media_public_profiles(manifest: dict, metadata: dict, root: Path = ROOT) -> list[dict]:
    if manifest.get("schema_version") != 1 or not isinstance(manifest.get("profiles"), list):
        raise SystemExit("Unsupported media manifest schema")
    profiles = manifest["profiles"]
    checked_stack_metadata(profiles, metadata, "media", root=root)
    manifest_path = root / "media-runtimes.json"
    public = []
    for profile in profiles:
        profile_id = profile["id"]
        if not all(isinstance(profile.get(key), str) and profile[key] for key in ("name", "runtime", "status", "script")):
            raise SystemExit(f"Incomplete media profile {profile_id}")
        if not isinstance(profile.get("tasks"), list) or not all(isinstance(task, str) and task for task in profile["tasks"]):
            raise SystemExit(f"Incomplete media tasks for {profile_id}")
        script = Path(profile["script"])
        if script.is_absolute() or ".." in script.parts or not (root / script).is_file():
            raise SystemExit(f"Invalid media script for {profile_id}")
        display = metadata[profile_id]
        public.append({
            "id": profile_id,
            "name": profile["name"],
            "runtime": profile["runtime"],
            "device": profile.get("device", "cuda"),
            "variant": profile.get("variant", ""),
            "status": profile["status"],
            "tasks": profile["tasks"],
            "modes": display.get("modes", []),
            "tier": display.get("tier", "burst"),
            "role": display.get("role", ""),
            "vramGb": display.get("vramGb"),
            "ramGb": display.get("ramGb"),
            "sourceUrl": profile_source_url(manifest_path, profile_id, root=root),
            "guideUrl": public_doc_url(display["guide"], root=root),
            "experimentUrl": public_doc_url(display["experiment"], root=root) if display.get("experiment") else None,
        })
    return public


def decision_public_profiles(manifest: dict, metadata: dict, root: Path = ROOT) -> list[dict]:
    if not manifest.get("version") or not isinstance(manifest.get("profiles"), list):
        raise SystemExit("Unsupported decision manifest schema")
    profiles = manifest["profiles"]
    checked_stack_metadata(profiles, metadata, "decisions", root=root)
    manifest_path = root / "decision-runtimes.json"
    public = []
    for profile in profiles:
        profile_id = profile["id"]
        if not all(isinstance(profile.get(key), str) and profile[key] for key in ("name", "engine", "type", "entrypoint")):
            raise SystemExit(f"Incomplete decision profile {profile_id}")
        if profile["type"] not in {"local", "api"}:
            raise SystemExit(f"Unknown decision type for {profile_id}")
        entrypoint = Path(profile["entrypoint"])
        if entrypoint.is_absolute() or ".." in entrypoint.parts or not (root / entrypoint).is_file():
            raise SystemExit(f"Invalid decision entrypoint for {profile_id}")
        display = metadata[profile_id]
        kind = "hosted" if profile["type"] == "api" else "local"
        public.append({
            "id": profile_id,
            "name": profile["name"],
            "engine": profile["engine"],
            "backbone": profile.get("backbone", ""),
            "kind": kind,
            "device": profile.get("device", "unspecified"),
            "tier": display.get("tier", "remote" if kind == "hosted" else "burst"),
            "role": display.get("role", ""),
            "vramGb": profile.get("vram_gb"),
            "ramGb": 0.0 if kind == "hosted" else (1.0 if profile.get("vram_gb", 0) else 1.5),
            "declaredLatencyMs": profile.get("expected_latency_ms"),
            "sourceUrl": profile_source_url(manifest_path, profile_id, root=root),
            "guideUrl": public_doc_url(display["guide"], root=root),
            "experimentUrl": public_doc_url(display["experiment"], root=root) if display.get("experiment") else None,
        })
    return public


def embedding_public_profiles(parsed: dict[str, dict], groups: dict[str, dict]) -> list[dict]:
    co_resident_ids = set()
    for group in groups.values():
        if group.get("exclusive") is False or group.get("swap") is False:
            co_resident_ids.update(group.get("members", []))
    public = []
    for model_id, source in parsed.items():
        cmd = source.get("cmd", "")
        if not cmd or source.get("unlisted", False) or "--embedding" not in cmd:
            continue
        is_coresident = model_id in co_resident_ids or "--n-gpu-layers 0" in cmd
        public.append({
            "id": model_id,
            "name": source.get("name", model_id),
            "description": source.get("description", ""),
            "engine": "llama.cpp-master",
            "tier": "co-resident" if is_coresident else "burst",
            "device": "cpu" if "--n-gpu-layers 0" in cmd else "cuda",
            "context": context_from_command(cmd),
            "vramGb": 0.0 if "--n-gpu-layers 0" in cmd else 1.0,
            "ramGb": 0.6,
            "recipeKind": "llama.cpp",
            "recipeLabel": "Portable llama.cpp command",
            "command": portable_command(source),
            "sourceUrl": SOURCE_BASE + "llama-swap.yaml",
        })
    return public


def _public_resolved_summary(resolved: dict) -> dict:
    """Public-safe summary of the resolved profile contract (zero host paths)."""
    c = resolved["contract"]
    return {
        "engineId": c["engine"]["id"],
        "engineKind": c["engine"]["kind"],
        "quant": c["weights"]["quant"],
        "drafter": drafter_name(c["drafter"]["kind"]),
        "kvType": c["kv_context"]["kv_type"],
        "context": resolved["runtime"]["context_label"],
        "preload": c["preload"],
        "env": c["env"],
    }


def validate_metadata_against_resolved(
    profile_id: str,
    display: dict,
    resolved: dict,
) -> None:
    """Fail loudly whenever dashboard metadata disagrees with the resolved profile contract."""
    contract = resolved["contract"]
    runtime = resolved["runtime"]
    actual_sig = resolved["signature"]

    if contract["engine"]["config"] and runtime["config_source"] == "missing":
        raise SystemExit(
            f"Dashboard profile {profile_id!r} references missing engine config "
            f"{contract['engine']['config']!r} (neither in vendor/ nor maintenance/configs/strata/)"
        )

    expected_sig = display.get("profileSignature")
    if not isinstance(expected_sig, str) or not expected_sig.startswith("sha256:"):
        raise SystemExit(
            f"Dashboard metadata for {profile_id!r} is missing a valid profileSignature "
            f"(expected {actual_sig}; resolved: {profile_resolver.format_contract_summary(resolved)})"
        )

    if expected_sig != actual_sig:
        raise SystemExit(
            f"Dashboard metadata drift for {profile_id!r}: "
            f"metadata profileSignature={expected_sig} != resolved {actual_sig}. "
            f"Resolved contract: {profile_resolver.format_contract_summary(resolved)}. "
            "Reconcile docs/dashboard-meta.json with llama-swap.yaml before regenerating."
        )

    if "preload" in display and bool(display["preload"]) != bool(contract["preload"]):
        raise SystemExit(
            f"Dashboard metadata preload mismatch for {profile_id!r}: "
            f"metadata preload={bool(display['preload'])} != resolved preload={contract['preload']}"
        )


def build_dashboard_payload(
    root: Path = ROOT,
    *,
    yaml_text: str | None = None,
    meta: dict | None = None,
) -> dict:
    """Resolve llama-swap.yaml, validate metadata bindings, and assemble dashboard payload."""
    resolved_all = profile_resolver.resolve_all_profiles(root=root, yaml_text=yaml_text)
    parsed = resolved_all["models"]
    macros = resolved_all["macros"]
    groups = resolved_all["groups"]
    preloaded = resolved_all["preload"]
    resolved_profiles = resolved_all["profiles"]

    meta = meta if meta is not None else json.loads((root / "docs" / "dashboard-meta.json").read_text())
    engines_meta_path = root / "docs" / "engines-meta.json"
    engines_meta = json.loads(engines_meta_path.read_text()) if engines_meta_path.is_file() else {}
    community_runs = validate_community_runs(
        json.loads((root / "docs" / "community-runs.json").read_text())
    )
    stack_meta = json.loads((root / "docs" / "stack-meta.json").read_text())
    media = media_public_profiles(
        json.loads((root / "media-runtimes.json").read_text()),
        stack_meta["media"],
        root=root,
    )
    decision_manifest = json.loads((root / "decision-runtimes.json").read_text())
    decisions = decision_public_profiles(decision_manifest, stack_meta["decisions"], root=root)
    embeddings = embedding_public_profiles(parsed, groups)

    # Router declarations for native decisions and media belong in their own
    # lanes, never in the token-generation ranking.
    native_decision_ids = {
        profile["model"] for profile in decision_manifest["profiles"]
        if profile.get("engine") == "llamacpp"
    }
    native_media_ids = {profile["id"] for profile in media}
    active_ids = {
        model_id
        for model_id, model in parsed.items()
        if model.get("cmd")
        and not model.get("unlisted", False)
        # Utility embedding profiles remain discoverable in the embeddings lane
        # and never enter the token-generation ranking.
        and "--embedding" not in model.get("cmd", "")
        and model_id not in native_decision_ids
        and model_id not in native_media_ids
        # llama-swap-managed media engines (reserved *_auto ids) are not LLMs.
        and not model_id.endswith("_auto")
    }
    metadata_ids = set(meta["models"])
    if active_ids != metadata_ids:
        missing = sorted(active_ids - metadata_ids)
        stale = sorted(metadata_ids - active_ids)
        raise SystemExit(
            f"Dashboard metadata mismatch; missing={missing or 'none'}, stale={stale or 'none'}"
        )

    public_models = []
    # Declared profiles with no measured throughput stay out of the ranking and
    # are listed separately; a missing measurement is never filled in.
    unmeasured = []
    for model_id, display in meta["models"].items():
        if model_id not in parsed:
            raise SystemExit(f"Dashboard model missing from llama-swap.yaml: {model_id}")
        source = parsed[model_id]
        if source.get("unlisted"):
            raise SystemExit(f"Dashboard model is marked unlisted: {model_id}")

        resolved = resolved_profiles[model_id]
        validate_metadata_against_resolved(model_id, display, resolved)

        context = resolved["runtime"]["context_label"]
        if context == "Custom":
            # testedContext is how far a benchmark went, not what is served.
            context = display.get("contextLabel") or display.get("testedContext") or context
        recipe_kind, recipe_label, command_text, config_excerpt = portable_recipe(
            source,
            macros=macros,
            root=root,
            raw_cfg=resolved["runtime"]["raw_config"],
        )
        aliases = source.get("aliases", [])
        is_preload = bool(resolved["contract"]["preload"])
        resolved_summary = _public_resolved_summary(resolved)

        if display.get("tps") is None:
            unmeasured.append(
                {
                    "id": model_id,
                    "name": display.get("displayName", source.get("name", model_id)),
                    "description": display.get("summary", source.get("description", "")),
                    "role": display.get("role", ""),
                    "tier": display.get("tier", "burst"),
                    "engine": display.get("engine", recipe_kind),
                    "modalities": display.get("modalities", ["Language"]),
                    "vramGb": display.get("vramGb"),
                    "ramGb": display.get("ramGb"),
                    "diskGb": display.get("diskGb"),
                    "nvmeStream": display.get("nvmeStream"),
                    "context": context,
                    "quant": display.get("quant"),
                    "tags": display.get("tags", []),
                    "aliases": aliases,
                    "profileSignature": resolved["signature"],
                    "resolvedProfile": resolved_summary,
                    "recipeKind": recipe_kind,
                    "recipeLabel": recipe_label,
                    "command": command_text,
                    "engineConfig": config_excerpt,
                    "sourceUrl": SOURCE_BASE + "llama-swap.yaml",
                }
            )
            continue

        bench_url = benchmark_source_url(display.get("benchmark"), model_id, root=root)
        public_models.append(
            {
                **display,
                "id": model_id,
                "name": display.get("displayName", source.get("name", model_id)),
                "description": display.get("summary", source.get("description", "")),
                "preload": is_preload,
                "aliases": aliases,
                "context": context,
                "profileSignature": resolved["signature"],
                "resolvedProfile": resolved_summary,
                "evidence": profile_evidence(display),
                "recipeKind": recipe_kind,
                "recipeLabel": recipe_label,
                "command": command_text,
                "engineConfig": config_excerpt,
                "sourceUrl": SOURCE_BASE + "llama-swap.yaml",
                "benchmarkUrl": bench_url,
            }
        )

    for card in meta.get("spotlight", []):
        if card.get("lane") == "language":
            card_id = card.get("modelId")
            if card_id not in resolved_profiles or card_id not in meta["models"]:
                raise SystemExit(f"Spotlight language card references unknown active model: {card_id!r}")
            card_sig = card.get("profileSignature")
            if card_sig is not None and card_sig != resolved_profiles[card_id]["signature"]:
                raise SystemExit(
                    f"Spotlight card drift for {card_id!r}: "
                    f"profileSignature={card_sig} != resolved {resolved_profiles[card_id]['signature']}"
                )

    measured_ids = {model["id"] for model in public_models}
    for entry in meta.get("mainModels", []):
        if entry["modelId"] not in measured_ids:
            raise SystemExit(f"Main model has no measured active profile: {entry['modelId']!r}")

    public_models.sort(key=lambda model: model["tps"], reverse=True)
    return {
        "generatedAt": meta["updated"],
        "system": meta["system"],
        "methodology": meta["methodology"],
        "preloadedModels": preloaded,
        "mainModels": meta.get("mainModels", []),
        "spotlight": meta.get("spotlight", []),
        "models": public_models,
        "unmeasured": unmeasured,
        "embeddings": embeddings,
        "media": media,
        "decisions": decisions,
        "engines": engines_meta,
        "roofline": meta.get("roofline", {}),
        "colabBurst": meta.get("colabBurst", {}),
        "hardwareTuning": meta.get("hardwareTuning", {}),
        "benchmarks": meta["benchmarks"],
        "progression": meta.get("progression", []),
        "inklingProgression": meta.get("inklingProgression", []),
        # Deliberately separate from models: community hardware must never
        # enter the local RTX 4070 ranking or its sort order.
        "communityRuns": community_runs,
        "archived": meta["archived"],
    }


def render_dashboard_js(
    root: Path = ROOT,
    *,
    yaml_text: str | None = None,
    meta: dict | None = None,
) -> tuple[str, dict]:
    payload = build_dashboard_payload(root=root, yaml_text=yaml_text, meta=meta)
    text = (
        "// Generated by docs/generate_dashboard_data.py. Do not edit by hand.\n"
        f"window.L3MS_DASHBOARD = {json.dumps(payload, indent=2)};\n"
    )
    return text, payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate or verify L3MS dashboard data")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Regenerate in memory and fail if docs/generated-models.js differs byte-for-byte",
    )
    parser.add_argument("--root", type=Path, default=ROOT, help="Repository root")
    args = parser.parse_args(argv)

    rendered, payload = render_dashboard_js(root=args.root)
    output_path = args.root / "docs" / "generated-models.js"

    if args.check:
        if not output_path.is_file():
            print(f"ERROR: missing {output_path}", file=sys.stderr)
            return 1
        existing = output_path.read_text(encoding="utf-8")
        if existing != rendered:
            diff = list(
                difflib.unified_diff(
                    existing.splitlines(),
                    rendered.splitlines(),
                    fromfile="checked-in docs/generated-models.js",
                    tofile="regenerated docs/generated-models.js",
                    n=2,
                )
            )
            print(
                f"ERROR: docs/generated-models.js is out of date ({len(diff)} diff line(s)). "
                "Run `python3 docs/generate_dashboard_data.py` to regenerate.",
                file=sys.stderr,
            )
            for line in diff[:40]:
                print(line, file=sys.stderr)
            return 1
        print(
            f"Verified {output_path.relative_to(args.root)} matches in-memory regeneration "
            f"({len(payload['models'])} measured, {len(payload['unmeasured'])} unmeasured profiles)."
        )
        return 0

    output_path.write_text(rendered, encoding="utf-8")
    print(
        f"Generated {output_path.relative_to(args.root)} with {len(payload['models'])} measured, "
        f"{len(payload['unmeasured'])} unmeasured, {len(payload['embeddings'])} embedding, "
        f"{len(payload['media'])} media, and {len(payload['decisions'])} decision profiles"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
