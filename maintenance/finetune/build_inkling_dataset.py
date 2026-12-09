#!/usr/bin/env python3
"""
maintenance/finetune/build_inkling_dataset.py

Stage 0/1 deterministic ETL packager:
  Cartebase Parquet Lake (data/lake/agent_trajectories/**/*.parquet)
    -> Inkling 2 Mini native SFT training JSONL  (sft_train.jsonl)
    -> Frozen temporal hold-out eval JSONL       (eval_holdout.jsonl)
    -> Mined user-correction DPO candidates      (dpo_candidates.jsonl)
    -> Full audit stats report                   (stats.json)

Features:
  - Strict temporal split (holds out most recent N days; zero leakage)
  - Canonical cross-harness tool normalization + explicit `tools` schemas
  - Second-pass secret/PII scrubbing (env keys, bearer tokens, provider API prefixes)
  - Pi llama-swap progress-bar noise stripping
  - Windowing to Colab-safe sequence budgets (~6k tokens default) without splitting tool pairs
  - Per-window `reasoning_effort` calibration (0.0 for no-thinking, 0.2 mixed, 0.9 thinking)
  - 100% live validation against Inkling 2 Mini's actual GGUF Jinja2 `chat_template`
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import struct
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import duckdb

DEFAULT_LAKE_DIR = Path.home() / "repos" / "cartebase" / "data" / "lake" / "agent_trajectories"
DEFAULT_OUT_DIR = Path(__file__).resolve().parents[2] / ".local" / "finetune" / "v1"

SYSTEM_PROMPT = (
    "You are a fast, concise, rigorous local coding and systems engineering assistant. "
    "Inspect before editing, prefer minimal targeted changes, verify with tests or commands, "
    "and answer directly without filler."
)

# Canonical tool definitions (OpenAI / Inkling `tools` schema)
TOOL_SCHEMAS: Dict[str, Dict[str, Any]] = {
    "bash": {
        "name": "bash",
        "description": "Execute a shell command in the workspace.",
        "parameters": {
            "type": "object",
            "properties": {"command": {"type": "string"}},
            "required": ["command"],
        },
    },
    "read_file": {
        "name": "read_file",
        "description": "Read contents of a file.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "start_line": {"type": "integer"},
                "end_line": {"type": "integer"},
            },
            "required": ["path"],
        },
    },
    "edit_file": {
        "name": "edit_file",
        "description": "Edit an existing file with targeted replacement or patch.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "target": {"type": "string"},
                "replacement": {"type": "string"},
            },
        },
    },
    "write_file": {
        "name": "write_file",
        "description": "Create or overwrite a file with given content.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "content": {"type": "string"},
            },
            "required": ["path"],
        },
    },
    "grep": {
        "name": "grep",
        "description": "Search file contents for a pattern.",
        "parameters": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string"},
                "path": {"type": "string"},
            },
        },
    },
    "glob": {
        "name": "glob",
        "description": "Find files matching a glob pattern or list a directory.",
        "parameters": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string"},
                "path": {"type": "string"},
            },
        },
    },
    "web_search": {
        "name": "web_search",
        "description": "Search the web or fetch a URL.",
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string"}, "url": {"type": "string"}},
        },
    },
    "subagent": {
        "name": "subagent",
        "description": "Delegate a scoped task or send a message to a subagent.",
        "parameters": {
            "type": "object",
            "properties": {"prompt": {"type": "string"}},
        },
    },
    "todo": {
        "name": "todo",
        "description": "Track ordered checklist steps for the current task.",
        "parameters": {
            "type": "object",
            "properties": {"steps": {"type": "array"}},
        },
    },
}

TOOL_ALIASES: Dict[str, str] = {
    "bash": "bash",
    "exec": "bash",
    "shell": "bash",
    "run_command": "bash",
    "command_status": "bash",
    "terminal": "bash",
    "read": "read_file",
    "read_file": "read_file",
    "view_file": "read_file",
    "view_file_outline": "read_file",
    "view_code_item": "read_file",
    "edit": "edit_file",
    "edit_file": "edit_file",
    "replace_file_content": "edit_file",
    "multi_replace_file_content": "edit_file",
    "apply_patch": "edit_file",
    "write": "write_file",
    "write_file": "write_file",
    "write_to_file": "write_file",
    "create_file": "write_file",
    "grep": "grep",
    "grep_search": "grep",
    "search_code": "grep",
    "ripgrep": "grep",
    "glob": "glob",
    "find_by_name": "glob",
    "list_dir": "glob",
    "list_files": "glob",
    "websearch": "web_search",
    "web_search": "web_search",
    "search_web": "web_search",
    "webfetch": "web_search",
    "web_fetch": "web_search",
    "read_url_content": "web_search",
    "agent": "subagent",
    "task": "subagent",
    "invoke_subagent": "subagent",
    "send_message": "subagent",
    "todowrite": "todo",
    "todo_write": "todo",
    "update_steps": "todo",
}

# Second-pass secret scrubber (belt-and-suspenders on top of Cartebase redaction)
EXTRA_SECRET_PATTERNS: List[Tuple[re.Pattern, str]] = [
    (re.compile(r"\b(sk-(?:proj-|ant-)?[A-Za-z0-9_\-]{20,})\b"), "[REDACTED_KEY]"),
    (re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{20,})\b"), "[REDACTED_GH_TOKEN]"),
    (re.compile(r"\b(AIza[0-9A-Za-z_\-]{30,})\b"), "[REDACTED_GOOGLE_KEY]"),
    (re.compile(r"\b(AKIA[0-9A-Z]{16})\b"), "[REDACTED_AWS_KEY]"),
    (re.compile(r"\b(xox[baprs]-[0-9A-Za-z\-]{15,})\b"), "[REDACTED_SLACK_TOKEN]"),
    (
        re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
        "[REDACTED_PRIVATE_KEY]",
    ),
    (
        re.compile(
            r"(?i)\b([A-Za-z_][A-Za-z0-9_]{0,63}"
            r"(?:KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|APIKEY))"
            r"\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s\"']+)"
        ),
        r"\1=[REDACTED]",
    ),
    (
        re.compile(r"(?i)(authorization[ :\"]+(?:bearer|basic|token)[ :\"]+)[A-Za-z0-9._~+/=-]{8,}"),
        r"\1[REDACTED]",
    ),
]

LLAMA_SWAP_BANNER_RE = re.compile(
    r"━+\s*\nllama-swap loading model:[^\n]*\n(?:[^\n]*\n){0,8}?━+\s*\n?",
    re.MULTILINE,
)

USER_CORRECTION_RE = re.compile(
    r"(?i)^\s*(?:no[,\.\!\s]|nope\b|wrong\b|don'?t\b|do not\b|stop\b|wait[,\s]|"
    r"actually[,\s]|instead[,\s]|revert\b|that'?s not\b|not what i\b|you missed\b)"
)


def scrub_text(text: str, counter: Counter) -> str:
    if not text:
        return ""
    cleaned = LLAMA_SWAP_BANNER_RE.sub("", text)
    for pat, repl in EXTRA_SECRET_PATTERNS:
        cleaned, n = pat.subn(repl, cleaned)
        if n:
            counter["secret_redactions"] += n
    return cleaned


def scrub_obj(obj: Any, counter: Counter) -> Any:
    if isinstance(obj, str):
        return scrub_text(obj, counter)
    if isinstance(obj, list):
        return [scrub_obj(x, counter) for x in obj]
    if isinstance(obj, dict):
        return {k: scrub_obj(v, counter) for k, v in obj.items()}
    return obj


def canonical_tool_name(raw_name: str) -> str:
    norm = re.sub(r"[^a-z0-9_]+", "_", (raw_name or "").strip().lower()).strip("_")
    if not norm:
        return "tool"
    return TOOL_ALIASES.get(norm, norm)


def build_tool_specs(used_names: List[str]) -> List[Dict[str, Any]]:
    specs: List[Dict[str, Any]] = []
    for name in sorted(set(used_names)):
        if name in TOOL_SCHEMAS:
            fn = TOOL_SCHEMAS[name]
        else:
            fn = {
                "name": name,
                "description": f"Invoke tool {name}.",
                "parameters": {"type": "object", "properties": {}},
            }
        specs.append({"type": "function", "function": fn})
    return specs


def parse_iso_utc(ts: Optional[str]) -> Optional[datetime]:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def convert_turns_to_inkling_messages(
    raw_turns: List[Dict[str, Any]],
    counter: Counter,
    max_tool_result_chars: int = 1600,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """
    Convert Cartebase normalized turns into strict Inkling 2 Mini OpenAI-style
    messages (with parsed dict tool_calls arguments & aligned tool responses).
    """
    messages: List[Dict[str, Any]] = []
    used_tools: List[str] = []
    call_counter = 0
    pending_calls: List[Tuple[str, str]] = []  # (call_id, canonical_name)

    for turn in raw_turns:
        role = turn.get("role")
        if role == "user":
            content = scrub_text(str(turn.get("content") or ""), counter).strip()
            if not content:
                continue
            pending_calls.clear()
            messages.append({"role": "user", "content": content})

        elif role == "assistant":
            thought = scrub_text(str(turn.get("thought") or ""), counter).strip()
            content = scrub_text(str(turn.get("content") or ""), counter).strip()
            raw_tcalls = turn.get("tool_calls") or []
            norm_tcalls: List[Dict[str, Any]] = []
            pending_calls.clear()

            for tc in raw_tcalls:
                if not isinstance(tc, dict):
                    continue
                cname = canonical_tool_name(str(tc.get("name") or ""))
                raw_in = tc.get("input")
                if isinstance(raw_in, dict):
                    args = scrub_obj(raw_in, counter)
                elif isinstance(raw_in, str):
                    try:
                        parsed = json.loads(raw_in)
                        args = scrub_obj(parsed, counter) if isinstance(parsed, dict) else {"raw": scrub_text(raw_in, counter)}
                    except Exception:
                        args = {"raw": scrub_text(raw_in, counter)}
                else:
                    args = {}

                call_counter += 1
                cid = str(tc.get("id") or f"call_{call_counter}")
                norm_tcalls.append({
                    "id": cid,
                    "type": "function",
                    "function": {"name": cname, "arguments": args},
                })
                used_tools.append(cname)
                pending_calls.append((cid, cname))

            if not thought and not content and not norm_tcalls:
                continue

            msg: Dict[str, Any] = {"role": "assistant", "content": content}
            if thought:
                msg["reasoning_content"] = thought
            if norm_tcalls:
                msg["tool_calls"] = norm_tcalls
            messages.append(msg)

        elif role == "tool_result":
            # Only emit tool_result if an assistant message precedes it in the stream
            if not messages or messages[-1]["role"] not in ("assistant", "tool"):
                continue
            out_text = scrub_text(str(turn.get("content") or ""), counter).strip()
            if len(out_text) > max_tool_result_chars:
                out_text = out_text[:max_tool_result_chars] + "\n...[truncated]"
            raw_cid = turn.get("tool_call_id")
            raw_tname = turn.get("tool_name")
            tname = canonical_tool_name(str(raw_tname)) if raw_tname else None
            cid = str(raw_cid) if raw_cid else None

            if not tname and cid:
                for p_cid, p_name in pending_calls:
                    if p_cid == cid:
                        tname = p_name
                        break
            if not tname and pending_calls:
                cid, tname = pending_calls.pop(0)
            if not tname:
                tname = "bash"

            tr_msg: Dict[str, Any] = {
                "role": "tool",
                "name": tname,
                "content": out_text or "(empty output)",
            }
            if cid:
                tr_msg["tool_call_id"] = cid
            messages.append(tr_msg)

    return messages, used_tools


def estimate_chars(msg: Dict[str, Any]) -> int:
    n = len(str(msg.get("content") or "")) + len(str(msg.get("reasoning_content") or ""))
    if msg.get("tool_calls"):
        n += len(json.dumps(msg["tool_calls"]))
    return n + 32


def compute_reasoning_effort(msgs: List[Dict[str, Any]]) -> float:
    asst = [m for m in msgs if m.get("role") == "assistant"]
    if not asst:
        return 0.0
    with_think = sum(1 for m in asst if (m.get("reasoning_content") or "").strip())
    ratio = with_think / len(asst)
    if ratio == 0.0:
        return 0.0
    if ratio >= 0.5:
        return 0.9
    return 0.2


def slice_into_windows(
    messages: List[Dict[str, Any]],
    max_chars: int = 24000,
    min_assistant_turns: int = 1,
) -> List[List[Dict[str, Any]]]:
    """
    Slice a normalized message list into self-contained windows that start on a
    `user` turn, end on an `assistant` turn, never split an assistant->tool pair,
    and fit comfortably within `max_chars` (~6k tokens at 24k chars).
    """
    # Trim leading non-user messages
    start = 0
    while start < len(messages) and messages[start]["role"] != "user":
        start += 1
    msgs = messages[start:]
    if not msgs:
        return []

    # Group into atomic blocks: either a user turn or (assistant + its tool results)
    blocks: List[List[Dict[str, Any]]] = []
    i = 0
    while i < len(msgs):
        m = msgs[i]
        if m["role"] == "user":
            blocks.append([m])
            i += 1
        elif m["role"] == "assistant":
            grp = [m]
            i += 1
            while i < len(msgs) and msgs[i]["role"] == "tool":
                grp.append(msgs[i])
                i += 1
            blocks.append(grp)
        else:
            # Orphan tool message -> skip
            i += 1

    windows: List[List[Dict[str, Any]]] = []
    cur: List[Dict[str, Any]] = []
    cur_chars = 0

    def flush() -> None:
        nonlocal cur, cur_chars
        # Trim trailing tool messages so window ends cleanly on an assistant turn
        trimmed = list(cur)
        while trimmed and trimmed[-1]["role"] != "assistant":
            trimmed.pop()
        asst_cnt = sum(1 for m in trimmed if m["role"] == "assistant")
        if trimmed and trimmed[0]["role"] == "user" and asst_cnt >= min_assistant_turns:
            windows.append(trimmed)
        cur = []
        cur_chars = 0

    for blk in blocks:
        blk_chars = sum(estimate_chars(m) for m in blk)
        if cur and cur_chars + blk_chars > max_chars:
            flush()
        # Only start a new window on a user block
        if not cur and blk[0]["role"] != "user":
            continue
        if blk_chars > max_chars:
            # Skip single oversized block rather than creating a broken truncated window
            continue
        cur.extend(blk)
        cur_chars += blk_chars

    flush()
    return windows


def extract_dpo_candidates(
    messages: List[Dict[str, Any]],
    meta: Dict[str, Any],
    max_prefix_msgs: int = 8,
) -> List[Dict[str, Any]]:
    """
    Mine user-correction patterns: (context, rejected=assistant_i, user_correction, chosen=assistant_j).
    """
    pairs: List[Dict[str, Any]] = []
    for i in range(1, len(messages) - 2):
        if messages[i]["role"] != "assistant":
            continue
        # Look for an immediate user message expressing correction/pushback
        u_idx = i + 1
        while u_idx < len(messages) and messages[u_idx]["role"] == "tool":
            u_idx += 1
        if u_idx >= len(messages) - 1 or messages[u_idx]["role"] != "user":
            continue
        u_text = str(messages[u_idx].get("content") or "").strip()
        if not u_text or len(u_text) > 800 or not USER_CORRECTION_RE.search(u_text):
            continue
        # Find the corrected assistant response immediately after the user correction
        a_next = u_idx + 1
        if a_next >= len(messages) or messages[a_next]["role"] != "assistant":
            continue
        prefix_start = max(0, i - max_prefix_msgs)
        while prefix_start < i and messages[prefix_start]["role"] != "user":
            prefix_start += 1
        prefix = messages[prefix_start:i]
        if not prefix:
            continue
        pairs.append({
            "source_agent": meta["source_agent"],
            "machine": meta["machine"],
            "teacher_model": meta["teacher_model"],
            "trajectory_id": meta["trajectory_id"],
            "prompt_messages": [{"role": "system", "content": SYSTEM_PROMPT}] + prefix,
            "rejected": messages[i],
            "user_correction": u_text,
            "chosen": messages[a_next],
        })
    return pairs


def extract_eval_samples(
    windows: List[List[Dict[str, Any]]],
    meta: Dict[str, Any],
    max_per_session: int = 2,
) -> List[Dict[str, Any]]:
    """Build Tier 1 replay probes from held-out temporal windows."""
    samples: List[Dict[str, Any]] = []
    for w_idx, win in enumerate(windows):
        if len(samples) >= max_per_session:
            break
        # Pick the first substantive assistant decision point in this window
        for idx in range(1, len(win)):
            if win[idx]["role"] != "assistant":
                continue
            prefix = win[:idx]
            if not prefix or prefix[0]["role"] != "user":
                continue
            expected = win[idx]
            used = [
                tc["function"]["name"]
                for m in win
                if m["role"] == "assistant"
                for tc in (m.get("tool_calls") or [])
            ]
            # Always declare core coding tools so model has realistic choices
            tools = build_tool_specs(used + ["bash", "read_file", "edit_file", "write_file", "grep", "glob"])
            samples.append({
                "eval_id": f"{meta['source_agent']}:{meta['trajectory_id'][:12]}:w{w_idx}:t{idx}",
                "source_agent": meta["source_agent"],
                "machine": meta["machine"],
                "teacher_model": meta["teacher_model"],
                "started_at": meta["started_at"],
                "reasoning_effort": compute_reasoning_effort([expected]),
                "tools": tools,
                "prompt_messages": [{"role": "system", "content": SYSTEM_PROMPT}] + prefix,
                "expected_assistant": expected,
            })
            break
    return samples


def read_gguf_chat_template(gguf_path: Path) -> str:
    with gguf_path.open("rb") as f:
        if f.read(4) != b"GGUF":
            raise ValueError(f"Not a GGUF file: {gguf_path}")
        _ver, _n_tensors, n_kv = struct.unpack("<IQQ", f.read(20))

        def read_str() -> str:
            n = struct.unpack("<Q", f.read(8))[0]
            return f.read(n).decode("utf-8", errors="replace")

        sizes = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}

        def skip_val(vtype: int) -> Any:
            if vtype == 8:
                return read_str()
            if vtype == 9:
                et, cnt = struct.unpack("<IQ", f.read(12))
                if et in sizes:
                    f.seek(sizes[et] * cnt, 1)
                else:
                    for _ in range(cnt):
                        skip_val(et)
                return None
            if vtype in sizes:
                f.seek(sizes[vtype], 1)
            return None

        for _ in range(n_kv):
            k = read_str()
            vt = struct.unpack("<I", f.read(4))[0]
            v = skip_val(vt)
            if k == "tokenizer.chat_template" and isinstance(v, str):
                return v
    raise ValueError(f"tokenizer.chat_template not found in {gguf_path}")


def validate_with_inkling_template(rows: List[Dict[str, Any]], gguf_path: Optional[Path]) -> Tuple[int, int]:
    """Render every row through Inkling 2 Mini's exact GGUF Jinja2 template."""
    if gguf_path is None or not gguf_path.is_file():
        return 0, 0
    import jinja2

    tmpl_src = read_gguf_chat_template(gguf_path)
    # Strip HF-specific {% generation %} / {% endgeneration %} extension tags for pure Jinja2 validation.
    jinja_src = re.sub(r"\{%-?\s*(?:end)?generation\s*-?%\}", "", tmpl_src)

    env = jinja2.Environment(autoescape=False)
    env.globals["raise_exception"] = lambda msg: (_ for _ in ()).throw(ValueError(msg))

    def _tojson(val: Any, sort_keys: bool = False, separators: Optional[Tuple[str, str]] = None) -> str:
        return json.dumps(val, ensure_ascii=False, sort_keys=sort_keys, separators=separators)

    env.filters["tojson"] = _tojson
    tmpl = env.from_string(jinja_src)

    passed = 0
    failed = 0
    for idx, r in enumerate(rows):
        try:
            rendered = tmpl.render(
                messages=r["messages"],
                tools=r.get("tools") or None,
                reasoning_effort=r.get("reasoning_effort", 0.9),
                add_generation_prompt=False,
            )
            if "<|content_model_end_sampling|>" not in rendered:
                raise ValueError("Missing <|content_model_end_sampling|> EOS token")
            passed += 1
        except Exception as exc:
            failed += 1
            if failed <= 5:
                print(f"[template FAIL row {idx}] {exc}", file=sys.stderr)
    return passed, failed


def find_default_inkling_gguf() -> Optional[Path]:
    for pat in (
        "/mnt/dev/models/unsloth/Inkling-2-Mini-GGUF/Inkling-2-Mini-UD-Q4_K_XL.gguf",
        "/mnt/dev/models/**/*Inkling*2*Mini*.gguf",
    ):
        matches = sorted(glob.glob(pat, recursive=True))
        for m in matches:
            if "dspark" not in m.lower() and "mmproj" not in m.lower():
                return Path(m)
    return None


def main() -> None:
    p = argparse.ArgumentParser(description="Build Inkling 2 Mini SFT / Eval / DPO datasets from Cartebase Parquet")
    p.add_argument("--lake-dir", default=str(DEFAULT_LAKE_DIR), help="Cartebase agent_trajectories Parquet dir")
    p.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR), help="Output directory for JSONL & stats")
    p.add_argument("--holdout-days", type=int, default=14, help="Days at end of timeline reserved for Tier 1 eval")
    p.add_argument("--max-chars", type=int, default=24000, help="Max chars per SFT training window (~6k tok at 24k)")
    p.add_argument("--min-assistant-turns", type=int, default=2, help="Minimum assistant turns per training window")
    p.add_argument("--sources", default="", help="Optional comma-separated source_agent allowlist")
    p.add_argument("--machines", default="", help="Optional comma-separated machine allowlist")
    p.add_argument(
        "--exclude-model-regex",
        default="",
        help="Optional case-insensitive regex of teacher models to exclude from training (e.g. local small models)",
    )
    p.add_argument("--gguf-path", default="", help="Optional Inkling 2 Mini GGUF path for Jinja2 template verification")
    p.add_argument("--skip-template-check", action="store_true", help="Skip live Jinja2 GGUF template verification")
    args = p.parse_args()

    lake_dir = Path(args.lake_dir).expanduser().resolve()
    out_dir = Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    pq_files = list(lake_dir.rglob("*.parquet"))
    if not pq_files:
        sys.exit(f"No parquet files found under {lake_dir}")

    con = duckdb.connect()
    rows = con.execute(
        f"""
        SELECT trajectory_id, source_agent, machine, model, workspace_dir,
               turn_count, tool_call_count, output_tokens, started_at, finished_at, turns_json
        FROM '{lake_dir}/**/*.parquet'
        ORDER BY started_at ASC
        """
    ).fetchall()
    con.close()

    src_filter = {s.strip() for s in args.sources.split(",") if s.strip()}
    mach_filter = {m.strip().lower() for m in args.machines.split(",") if m.strip()}
    excl_model_re = re.compile(args.exclude_model_regex, re.I) if args.exclude_model_regex else None

    parsed_rows = []
    dates: List[datetime] = []
    for r in rows:
        tid, src, mach, model, ws, tcnt, tccnt, out_tok, s_at, f_at, tjson = r
        if src_filter and src not in src_filter:
            continue
        if mach_filter and str(mach).lower() not in mach_filter:
            continue
        dt = parse_iso_utc(s_at)
        if dt:
            dates.append(dt)
        parsed_rows.append((tid, src, mach, model, ws, tcnt, tccnt, out_tok, s_at, f_at, tjson, dt))

    if not parsed_rows:
        sys.exit("No matching trajectories after filtering.")

    max_dt = max(dates) if dates else datetime.now(timezone.utc)
    cutoff_dt = max_dt - timedelta(days=args.holdout_days)

    counter: Counter = Counter()
    sft_train: List[Dict[str, Any]] = []
    eval_holdout: List[Dict[str, Any]] = []
    dpo_candidates: List[Dict[str, Any]] = []

    by_source_train: Counter = Counter()
    by_model_train: Counter = Counter()
    by_effort_train: Counter = Counter()
    by_tool_calls: Counter = Counter()
    est_train_asst_tokens = 0

    for tid, src, mach, model, ws, tcnt, tccnt, out_tok, s_at, f_at, tjson, dt in parsed_rows:
        try:
            raw_turns = json.loads(tjson or "[]")
        except Exception:
            counter["bad_turns_json"] += 1
            continue
        if not raw_turns:
            counter["empty_sessions"] += 1
            continue

        messages, used_tools = convert_turns_to_inkling_messages(raw_turns, counter)
        if not messages:
            counter["empty_after_norm"] += 1
            continue

        for tn in used_tools:
            by_tool_calls[tn] += 1

        meta = {
            "trajectory_id": tid,
            "source_agent": src,
            "machine": mach,
            "teacher_model": model or "unknown",
            "started_at": s_at,
        }

        is_holdout = dt is not None and dt >= cutoff_dt
        windows = slice_into_windows(
            messages,
            max_chars=args.max_chars,
            min_assistant_turns=1 if is_holdout else args.min_assistant_turns,
        )
        if not windows:
            counter["dropped_short_or_oversized"] += 1
            continue

        if is_holdout:
            counter["holdout_sessions"] += 1
            eval_holdout.extend(extract_eval_samples(windows, meta, max_per_session=2))
            continue

        if excl_model_re and excl_model_re.search(str(meta["teacher_model"])):
            counter["excluded_teacher_model"] += 1
            continue

        counter["train_sessions"] += 1
        dpo_candidates.extend(extract_dpo_candidates(messages, meta))

        for w_idx, win in enumerate(windows):
            win_tools = [
                tc["function"]["name"]
                for m in win
                if m["role"] == "assistant"
                for tc in (m.get("tool_calls") or [])
            ]
            tools = build_tool_specs(win_tools) if win_tools else []
            effort = compute_reasoning_effort(win)
            asst_chars = sum(
                len(str(m.get("content") or ""))
                + len(str(m.get("reasoning_content") or ""))
                + (len(json.dumps(m["tool_calls"])) if m.get("tool_calls") else 0)
                for m in win
                if m["role"] == "assistant"
            )
            approx_asst_tok = max(1, asst_chars // 4)
            est_train_asst_tokens += approx_asst_tok

            sft_train.append({
                "id": f"{src}:{mach}:{tid}:w{w_idx}",
                "reasoning_effort": effort,
                "tools": tools,
                "messages": [{"role": "system", "content": SYSTEM_PROMPT}] + win,
                "meta": {
                    **meta,
                    "window_index": w_idx,
                    "assistant_turns": sum(1 for m in win if m["role"] == "assistant"),
                    "approx_assistant_tokens": approx_asst_tok,
                },
            })
            by_source_train[src] += 1
            by_model_train[meta["teacher_model"]] += 1
            by_effort_train[str(effort)] += 1

    # Validate 100% of SFT rows against Inkling 2 Mini's real GGUF chat_template
    tmpl_passed, tmpl_failed = 0, 0
    gguf_path = Path(args.gguf_path).expanduser() if args.gguf_path else find_default_inkling_gguf()
    if not args.skip_template_check and gguf_path and gguf_path.is_file():
        tmpl_passed, tmpl_failed = validate_with_inkling_template(sft_train, gguf_path)
        if tmpl_failed > 0:
            sys.exit(f"ERROR: {tmpl_failed} SFT rows failed Inkling 2 Mini Jinja2 chat_template validation!")

    def write_jsonl(path: Path, items: List[Dict[str, Any]]) -> None:
        with path.open("w", encoding="utf-8") as fh:
            for item in items:
                fh.write(json.dumps(item, ensure_ascii=False) + "\n")

    write_jsonl(out_dir / "sft_train.jsonl", sft_train)
    write_jsonl(out_dir / "eval_holdout.jsonl", eval_holdout)
    write_jsonl(out_dir / "dpo_candidates.jsonl", dpo_candidates)

    stats = {
        "lake_dir": str(lake_dir),
        "out_dir": str(out_dir),
        "total_input_sessions": len(parsed_rows),
        "temporal_cutoff_utc": cutoff_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "max_session_date_utc": max_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "holdout_days": args.holdout_days,
        "train_sessions": counter["train_sessions"],
        "holdout_sessions": counter["holdout_sessions"],
        "sft_train_windows": len(sft_train),
        "approx_sft_assistant_tokens": est_train_asst_tokens,
        "eval_holdout_probes": len(eval_holdout),
        "dpo_candidate_pairs": len(dpo_candidates),
        "secret_redactions_second_pass": counter["secret_redactions"],
        "gguf_template_validated": str(gguf_path) if (tmpl_passed or tmpl_failed) else None,
        "gguf_template_passed": tmpl_passed,
        "gguf_template_failed": tmpl_failed,
        "train_windows_by_source": dict(by_source_train.most_common()),
        "train_windows_by_reasoning_effort": dict(by_effort_train.most_common()),
        "top_teacher_models": dict(by_model_train.most_common(15)),
        "top_canonical_tools": dict(by_tool_calls.most_common(15)),
    }
    (out_dir / "stats.json").write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
