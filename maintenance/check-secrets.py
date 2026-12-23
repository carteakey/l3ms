#!/usr/bin/env python3
"""check-secrets.py - refuse commits that contain API keys or private keys.

  maintenance/check-secrets.py --staged   lines added by the staged changes (the pre-commit hook)
  maintenance/check-secrets.py --all      every tracked file

Prints file, line and kind, never the value. A line that is a deliberate fake may end with: secret-ok
Enable the hook once per clone: git config core.hooksPath .githooks
"""
import re
import subprocess
import sys

KINDS = {
    "llama-swap key": r"\bl3ms-[0-9a-f]{32,}\b",
    "Hugging Face token": r"\bhf_[A-Za-z0-9]{30,}\b",
    "GitHub token": r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{50,})\b",
    "Anthropic or OpenAI key": r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{32,}",
    "Google API key": r"\bAIza[A-Za-z0-9_-]{35}\b",
    "AWS key id": r"\bAKIA[A-Z0-9]{16}\b",
    "Slack token": r"\bxox[abprs]-[A-Za-z0-9-]{20,}",
    "Tailscale key": r"\btskey-[a-z]+-[A-Za-z0-9]{10,}",
    "private key": r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----",
}
RULES = [(kind, re.compile(rx)) for kind, rx in KINDS.items()]


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True).stdout.decode("utf-8", "replace")


def staged():
    path, line = "?", 0
    for raw in git("diff", "--cached", "--no-ext-diff", "--no-color", "--text", "-U0").split("\n"):
        if raw.startswith("+++ "):
            path = raw[4:].removeprefix("b/")
        elif raw.startswith("@@"):
            line = int(re.search(r"\+(\d+)", raw).group(1)) - 1
        elif raw.startswith("+"):
            line += 1
            yield path, line, raw[1:]


def tracked():
    for path in filter(None, git("ls-files", "-z").split("\0")):
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                for n, text in enumerate(f, 1):
                    yield path, n, text
        except OSError:
            continue


def main():
    if sys.argv[1:] not in (["--staged"], ["--all"]):
        sys.exit(__doc__)
    hits = [(p, n, k) for p, n, t in (staged() if sys.argv[1] == "--staged" else tracked())
            if not t.rstrip().endswith("secret-ok") for k, rx in RULES if rx.search(t)]
    for path, n, kind in hits:
        print(f"{path}:{n}: {kind}", file=sys.stderr)
    if hits:
        sys.exit("check-secrets: remove the value (read it from the environment instead), then commit again.")


main()
