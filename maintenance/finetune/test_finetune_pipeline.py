#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
import unittest
from collections import Counter
from pathlib import Path

FINETUNE_DIR = Path(__file__).resolve().parent
if str(FINETUNE_DIR) not in sys.path:
    sys.path.insert(0, str(FINETUNE_DIR))

from build_inkling_dataset import (  # noqa: E402
    canonical_tool_name,
    compute_reasoning_effort,
    convert_turns_to_inkling_messages,
    extract_dpo_candidates,
    scrub_text,
    slice_into_windows,
)
from colab_train_inkling_qlora import (  # noqa: E402
    interleave_rows_by_group,
    resolve_target_modules,
)
from eval_inkling_baseline import score_prediction  # noqa: E402


class BuildInklingDatasetTests(unittest.TestCase):
    def test_canonical_tool_mapping_and_secret_scrubbing(self) -> None:
        self.assertEqual(canonical_tool_name("run_command"), "bash")
        self.assertEqual(canonical_tool_name("Bash"), "bash")
        self.assertEqual(canonical_tool_name("replace_file_content"), "edit_file")
        self.assertEqual(canonical_tool_name("view_file"), "read_file")

        cnt: Counter = Counter()
        raw = "export MY_KEY=abc123 sk-proj-1234567890abcdefghij1234567890"  # secret-ok
        cleaned = scrub_text(raw, cnt)
        self.assertNotIn("abc123", cleaned)
        self.assertNotIn("1234567890abcdefghij", cleaned)
        self.assertGreaterEqual(cnt["secret_redactions"], 2)

    def test_convert_and_window_preserves_tool_pairs_and_effort(self) -> None:
        cnt: Counter = Counter()
        turns = [
            {"role": "user", "content": "check disk"},
            {
                "role": "assistant",
                "thought": "Run df -hlT",
                "content": "",
                "tool_calls": [{"id": "c1", "name": "run_command", "input": '{"command": "df -hlT"}'}],
            },
            {"role": "tool_result", "tool_call_id": "c1", "content": "/dev/nvme0n1 50%"},
            {"role": "assistant", "thought": "Report result", "content": "Disk is 50% full."},
        ]
        msgs, tools = convert_turns_to_inkling_messages(turns, cnt)
        self.assertEqual(tools, ["bash"])
        self.assertEqual([m["role"] for m in msgs], ["user", "assistant", "tool", "assistant"])
        # Tool call arguments MUST be a parsed dict for Inkling 2 Mini's Jinja2 template
        self.assertIsInstance(msgs[1]["tool_calls"][0]["function"]["arguments"], dict)
        self.assertEqual(msgs[2]["name"], "bash")
        self.assertEqual(compute_reasoning_effort(msgs), 0.9)

        windows = slice_into_windows(msgs, max_chars=24000, min_assistant_turns=2)
        self.assertEqual(len(windows), 1)
        self.assertEqual(windows[0][0]["role"], "user")
        self.assertEqual(windows[0][-1]["role"], "assistant")

    def test_no_thinking_effort_is_zero(self) -> None:
        msgs = [
            {"role": "user", "content": "hi"},
            {"role": "assistant", "content": "hello"},
        ]
        self.assertEqual(compute_reasoning_effort(msgs), 0.0)

    def test_dpo_correction_mining(self) -> None:
        msgs = [
            {"role": "user", "content": "check disk usage"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "bash", "arguments": {"command": "df -h"}}}]},
            {"role": "tool", "name": "bash", "content": "hung on nfs"},
            {"role": "user", "content": "no, use df -hlT for local filesystems only"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "c2", "type": "function", "function": {"name": "bash", "arguments": {"command": "df -hlT"}}}]},
        ]
        meta = {"source_agent": "claude_code", "machine": "kpc", "teacher_model": "claude-opus-5-5", "trajectory_id": "t1"}
        pairs = extract_dpo_candidates(msgs, meta)
        self.assertEqual(len(pairs), 1)
        self.assertEqual(pairs[0]["rejected"]["tool_calls"][0]["function"]["arguments"]["command"], "df -h")
        self.assertEqual(pairs[0]["chosen"]["tool_calls"][0]["function"]["arguments"]["command"], "df -hlT")

    def test_eval_scorer(self) -> None:
        sample = {
            "eval_id": "test:1",
            "source_agent": "codex",
            "teacher_model": "gpt-6-luna",
            "tools": [{"type": "function", "function": {"name": "bash"}}],
            "expected_assistant": {
                "role": "assistant",
                "tool_calls": [{"function": {"name": "bash", "arguments": {"command": "ls"}}}],
            },
        }
        resp = {
            "choices": [{
                "finish_reason": "tool_calls",
                "message": {
                    "content": "",
                    "reasoning_content": "list files",
                    "tool_calls": [{"function": {"name": "bash", "arguments": '{"command": "ls -la"}'}}],
                },
            }],
            "usage": {"completion_tokens": 20},
        }
        scored = score_prediction(sample, resp, 0.5)
        self.assertTrue(scored["eos_clean"])
        self.assertTrue(scored["tool_decision_match"])
        self.assertTrue(scored["tool_schema_valid"])
        self.assertTrue(scored["first_tool_match"])
        self.assertEqual(scored["decode_tps"], 40.0)

    def test_colab_trainer_target_scopes_and_interleaving(self) -> None:
        self.assertEqual(resolve_target_modules("attn"), ["q_proj", "k_proj", "v_proj", "o_proj"])
        self.assertEqual(
            resolve_target_modules("attn+moe"),
            ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        )
        with self.assertRaises(ValueError):
            resolve_target_modules("invalid")

        rows = [
            {"id": 1, "source_agent": "claude", "repo": "l3ms"},
            {"id": 2, "source_agent": "claude", "repo": "l3ms"},
            {"id": 3, "source_agent": "codex", "repo": "cartebase"},
            {"id": 4, "source_agent": "ultraterminal", "repo": "cedar"},
        ]
        interleaved = interleave_rows_by_group(rows)
        self.assertEqual(len(interleaved), 4)
        # First 3 elements must come from 3 distinct (source, repo) groups
        self.assertEqual(len({(r["source_agent"], r["repo"]) for r in interleaved[:3]}), 3)


if __name__ == "__main__":
    unittest.main()
