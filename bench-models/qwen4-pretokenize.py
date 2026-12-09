#!/usr/bin/env python3
"""Pretokenize a chat prompt with Strata's own tokenizer (the pack's vocab.json/merges.txt), as serve/server.py does.

usage: qwen4-pretokenize.py STRATA_Q4_DIR TOKENIZER_DIR OUT_FILE "prompt text"
Writes comma-separated ids for <|im_start|>user ... <|im_start|>assistant with thinking off."""
import json, sys
from pathlib import Path
q, tdir, out, prompt = sys.argv[1:5]
sys.path[:0] = [q, f"{q}/tools", f"{q}/serve"]
import strata_tokenizer as ST
t = Path(tdir)
vocab = json.loads((t / "vocab.json").read_text(encoding="utf-8"))
tokens = [None] * len(vocab)
for s, i in vocab.items():
    tokens[i] = s
cfg = json.loads((t / "tokenizer.json").read_text(encoding="utf-8"))
tok = ST.Tokenizer(tokens, (t / "merges.txt").read_text(encoding="utf-8").split("\n"), json.loads((t / "token_type.json").read_text()),
                   cfg.get("pre") or "qwen35", cfg.get("special_ids") or None, normalizer=cfg.get("normalizer"))
ids = tok.encode(f"<|im_start|>user\n{prompt}<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n", parse_special=True)
Path(out).write_text(",".join(map(str, ids)))
print(len(ids), ids[:3], ids[-4:])
