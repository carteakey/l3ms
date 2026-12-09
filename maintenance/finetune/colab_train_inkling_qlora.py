#!/usr/bin/env python3
"""
maintenance/finetune/colab_train_inkling_qlora.py

Unsloth QLoRA fine-tuning + GGUF export script for Thinking Machines Lab
Inkling 2 Mini (26.4B total / ~3.4B raw, ~5.4B effective active looped MoE),
designed to run on Google Colab A100 (40/80 GB) or G4 (96 GB) via
`maintenance/colab/run-job.sh`.

Key Inkling 2 Mini invariants enforced here:
  1. Uses Inkling 2 Mini's native chat_template, which already wraps assistant
     turns in `{%- generation -%}...{%- endgeneration -%}` markers -> TRL
     `assistant_only_loss=True` masks loss strictly to assistant tokens
     (thinking + content + tool calls + `<|content_model_end_sampling|>`).
  2. Respects per-sample `reasoning_effort` (`0.0` for direct/no-thinking
     samples vs `0.7`–`0.9` for samples with real `reasoning_content`).
  3. Attention-only LoRA default (`q/k/v/o_proj`, `r=32, alpha=64`) per
     `harness-hub/Inkling-2-Mini-pi-adapted`: keeps MoE experts frozen across
     the 3x looped core (`blk.6–17`), preserves 97–101% frozen drafter
     (`DFlash 2` / `DSpark`) acceptance, and enables zero-expert-requantization
     local merges into `UD-Q4_K_XL` / `GSQ-RCO-IQ3_S` via `llama-export-lora`.
     Pass `--target-scope attn+moe` for Stage 2 ablations.
  4. Conservative LR (`5e-5` SFT default; use `1e-5`–`2e-5` for DPO/RL) and
     deterministic round-robin interleaving across `(source, repo/workspace)`
     so every optimizer step mixes diverse projects/domains.
  5. Periodic `.tar.gz` checkpoint snapshots for Drive/off-VM safety against
     Colab's 24h `/content` wipe (avoids Drive Errno 5 on loose files).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import tarfile
from collections import defaultdict, deque
from pathlib import Path
from typing import Any, Dict, List

ATTN_TARGET_MODULES: List[str] = ["q_proj", "k_proj", "v_proj", "o_proj"]
MOE_TARGET_MODULES: List[str] = ["gate_proj", "up_proj", "down_proj"]


def resolve_target_modules(scope: str) -> List[str]:
    if scope == "attn":
        return list(ATTN_TARGET_MODULES)
    if scope == "attn+moe":
        return list(ATTN_TARGET_MODULES) + list(MOE_TARGET_MODULES)
    raise ValueError(f"Unsupported --target-scope {scope!r}; expected 'attn' or 'attn+moe'")


def row_interleave_key(row: Dict[str, Any]) -> str:
    meta = row.get("meta") if isinstance(row.get("meta"), dict) else {}
    pool = (
        row.get("source_pool")
        or meta.get("source_pool")
        or row.get("source_agent")
        or meta.get("source_agent")
        or "default"
    )
    repo = (
        row.get("repo")
        or meta.get("repo")
        or row.get("workspace")
        or meta.get("workspace")
        or row.get("workspace_dir")
        or meta.get("workspace_dir")
        or row.get("project")
        or meta.get("project")
        or meta.get("machine")
        or meta.get("teacher_model")
        or "general"
    )
    return f"{pool}::{repo}"


def interleave_rows_by_group(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Round-robin interleave rows across (source_pool/harness, repo/workspace) buckets."""
    buckets: Dict[str, deque] = defaultdict(deque)
    for row in rows:
        buckets[row_interleave_key(row)].append(row)
    # Deterministic bucket order: largest pools first, then lexical key.
    keys = sorted(buckets.keys(), key=lambda k: (-len(buckets[k]), k))
    out: List[Dict[str, Any]] = []
    active = deque(keys)
    while active:
        k = active.popleft()
        q = buckets[k]
        out.append(q.popleft())
        if q:
            active.append(k)
    return out


def load_jsonl_rows(path: Path, limit: int = 0) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as fh:
        for idx, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            if not isinstance(obj, dict) or not obj.get("messages"):
                raise ValueError(f"{path}:{idx}: missing 'messages'")
            rows.append(obj)
            if limit > 0 and len(rows) >= limit:
                break
    return rows


def validate_inkling_row(row: Dict[str, Any]) -> None:
    """Assert strict Inkling 2 Mini chat_template invariants before training."""
    for msg in row["messages"]:
        if msg.get("role") == "assistant" and msg.get("tool_calls"):
            for tc in msg["tool_calls"]:
                fn = tc.get("function") or {}
                args = fn.get("arguments", {})
                if not isinstance(args, dict):
                    raise ValueError(
                        f"tool_call arguments must be a parsed dict, got {type(args).__name__}"
                    )


def tar_directory(src_dir: Path, dst_tar: Path) -> None:
    dst_tar.parent.mkdir(parents=True, exist_ok=True)
    tmp_tar = dst_tar.with_suffix(".tmp.tar.gz")
    with tarfile.open(tmp_tar, "w:gz") as tf:
        tf.add(src_dir, arcname=src_dir.name)
    tmp_tar.replace(dst_tar)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Unsloth QLoRA trainer for Inkling 2 Mini")
    p.add_argument("--dataset-jsonl", required=True, help="Path to Inkling-formatted sft_train.jsonl")
    p.add_argument("--eval-jsonl", default=None, help="Optional validation JSONL for eval loss tracking")
    p.add_argument("--output-dir", default="/content/outputs/inkling-personal-v1", help="Local checkpoint/output dir")
    p.add_argument("--drive-backup-dir", default=None, help="Optional dir to write .tar.gz checkpoint archives")
    p.add_argument("--model-name", default="unsloth/Inkling-2-Mini", help="Base HF/Unsloth model ID")
    p.add_argument("--max-seq-length", type=int, default=8192, help="Max packed sequence length")
    p.add_argument(
        "--target-scope",
        choices=["attn", "attn+moe"],
        default="attn",
        help="LoRA target scope: 'attn' (q/k/v/o only, default — preserves DFlash 2 & enables zero-MoE-requant merge) or 'attn+moe'",
    )
    p.add_argument("--lora-r", type=int, default=32, help="LoRA rank (default: 32 per Inkling harness-adapter recipe)")
    p.add_argument("--lora-alpha", type=int, default=64, help="LoRA alpha (default: 64, alpha/r=2)")
    p.add_argument("--lr", type=float, default=5e-5, help="Peak learning rate (5e-5 SFT default; 1e-5..2e-5 for DPO/RL)")
    p.add_argument("--epochs", type=float, default=1.0, help="Number of training epochs")
    p.add_argument("--max-steps", type=int, default=-1, help="Optional step cap (>0 overrides epochs)")
    p.add_argument("--batch-size", type=int, default=1, help="Per-device train batch size")
    p.add_argument("--grad-accum", type=int, default=8, help="Gradient accumulation steps")
    p.add_argument("--save-steps", type=int, default=100, help="Checkpoint interval (steps)")
    p.add_argument("--limit", type=int, default=0, help="Optional row limit for smoke runs")
    p.add_argument(
        "--no-interleave-by-group",
        action="store_true",
        help="Disable round-robin interleaving across (source_pool/harness, repo/workspace)",
    )
    p.add_argument(
        "--export-gguf",
        default="none",
        help="GGUF export on Colab ('none' default for attention-only LoRA -> local llama-export-lora merge; or 'q4_k_m', 'q8_0', 'f16')",
    )
    p.add_argument("--seed", type=int, default=3407, help="Random seed")
    p.add_argument("--dry-run", action="store_true", help="Validate JSONL rows locally without loading GPU/Unsloth")
    return p.parse_args()


def main() -> None:
    args = parse_args()
    target_modules = resolve_target_modules(args.target_scope)
    dataset_path = Path(args.dataset_jsonl).expanduser().resolve()
    rows = load_jsonl_rows(dataset_path, limit=args.limit)
    for row in rows:
        validate_inkling_row(row)

    group_keys = {row_interleave_key(r) for r in rows}
    if not args.no_interleave_by_group and len(group_keys) > 1:
        rows = interleave_rows_by_group(rows)

    eff_counts: Dict[str, int] = {}
    for r in rows:
        k = str(r.get("reasoning_effort", 0.9))
        eff_counts[k] = eff_counts.get(k, 0) + 1

    print(
        f"Validated {len(rows):,} training trajectories from {dataset_path} "
        f"(scope={args.target_scope} targets={target_modules}, r={args.lora_r}, alpha={args.lora_alpha}, "
        f"lr={args.lr:g}, interleave_groups={len(group_keys)}, reasoning_effort={eff_counts})"
    )
    if args.dry_run:
        print("dry_run=true: skipping Unsloth model load and training.")
        return

    # Late imports so --dry-run runs on CPU-only machines without Unsloth/PyTorch.
    import torch
    from datasets import Dataset
    from transformers import TrainerCallback
    from trl import SFTConfig, SFTTrainer
    from unsloth import FastLanguageModel

    out_dir = Path(args.output_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    backup_dir = Path(args.drive_backup_dir).expanduser().resolve() if args.drive_backup_dir else None

    print(f"Loading {args.model_name} (4-bit QLoRA, max_seq_length={args.max_seq_length})...")
    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=args.model_name,
        max_seq_length=args.max_seq_length,
        dtype=None,
        load_in_4bit=True,
    )

    # Attention-only by default (q/k/v/o); pass --target-scope attn+moe for Stage 2 ablations.
    model = FastLanguageModel.get_peft_model(
        model,
        r=args.lora_r,
        lora_alpha=args.lora_alpha,
        lora_dropout=0.0,
        target_modules=target_modules,
        bias="none",
        use_gradient_checkpointing="unsloth",
        random_state=args.seed,
    )

    def render_example(row: Dict[str, Any]) -> Dict[str, Any]:
        text = tokenizer.apply_chat_template(
            row["messages"],
            tools=row.get("tools") or None,
            reasoning_effort=row.get("reasoning_effort", 0.9),
            tokenize=False,
            add_generation_prompt=False,
        )
        return {"text": text}

    # Build Hugging Face Dataset preserving native assistant-only generation spans.
    train_ds = Dataset.from_list(
        [
            {
                "messages": r["messages"],
                "tools": r.get("tools") or [],
                "reasoning_effort": r.get("reasoning_effort", 0.9),
                **render_example(r),
            }
            for r in rows
        ]
    )

    eval_ds = None
    if args.eval_jsonl:
        eval_rows = load_jsonl_rows(Path(args.eval_jsonl).expanduser().resolve())
        for r in eval_rows:
            validate_inkling_row(r)
        eval_ds = Dataset.from_list([render_example(r) for r in eval_rows])

    class TarCheckpointCallback(TrainerCallback):
        def on_save(self, cb_args, state, control, **kwargs):
            if backup_dir is None:
                return
            ckpt = out_dir / f"checkpoint-{state.global_step}"
            if ckpt.is_dir():
                tar_path = backup_dir / f"{out_dir.name}-step-{state.global_step}.tar.gz"
                print(f"[backup] archiving {ckpt} -> {tar_path}")
                tar_directory(ckpt, tar_path)

    sft_config = SFTConfig(
        output_dir=str(out_dir),
        per_device_train_batch_size=args.batch_size,
        gradient_accumulation_steps=args.grad_accum,
        learning_rate=args.lr,
        lr_scheduler_type="cosine",
        warmup_ratio=0.05,
        num_train_epochs=args.epochs,
        max_steps=args.max_steps,
        max_length=args.max_seq_length,
        optim="adamw_8bit",
        weight_decay=0.01,
        bf16=torch.cuda.is_bf16_supported(),
        fp16=not torch.cuda.is_bf16_supported(),
        logging_steps=10,
        save_strategy="steps",
        save_steps=args.save_steps,
        save_total_limit=3,
        eval_strategy="steps" if eval_ds is not None else "no",
        eval_steps=args.save_steps if eval_ds is not None else None,
        assistant_only_loss=True,
        packing=True,
        seed=args.seed,
        report_to="none",
    )

    trainer = SFTTrainer(
        model=model,
        processing_class=tokenizer,
        train_dataset=train_ds,
        eval_dataset=eval_ds,
        args=sft_config,
        callbacks=[TarCheckpointCallback()] if backup_dir else [],
    )

    print("Starting Unsloth QLoRA training...")
    train_stats = trainer.train()
    print(f"Training complete: {train_stats}")

    adapter_dir = out_dir / "lora_adapter"
    model.save_pretrained(str(adapter_dir))
    tokenizer.save_pretrained(str(adapter_dir))
    if backup_dir is not None:
        tar_directory(adapter_dir, backup_dir / f"{out_dir.name}-lora-final.tar.gz")

    if args.export_gguf and args.export_gguf.lower() != "none":
        gguf_dir = out_dir / "gguf_export"
        gguf_dir.mkdir(parents=True, exist_ok=True)
        print(f"Exporting merged GGUF ({args.export_gguf}) -> {gguf_dir}...")
        model.save_pretrained_gguf(
            str(gguf_dir),
            tokenizer,
            quantization_method=args.export_gguf,
        )
        if backup_dir is not None:
            for gf in gguf_dir.glob("*.gguf"):
                shutil.copy2(gf, backup_dir / gf.name)
                print(f"[backup] copied {gf.name} -> {backup_dir}")


if __name__ == "__main__":
    main()
