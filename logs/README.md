# logs/ policy

Text evidence stays tracked: `.log`, `.json`, `.jsonl`, and `.md` files under
`logs/` are the bench and eval record, so keep committing them.

Large binary artifacts are ignored for new files only: `logs/**/*.bin` and
`logs/**/*.png` match `.gitignore`. Already-tracked `.bin`/`.png` files (expert
profiles and eval cards) stay tracked; nothing was removed from history. If a
new binary is genuine evidence, force-add it deliberately (`git add -f <path>`)
and say why in the commit message.

`.local/` is disposable per-host scratch, never the sole home of durable evidence.
See [the local workspace policy](../docs/local-workspace-policy.md) before cleanup.
Current preserved indexes include [NemoChonk recovery](results/nemochonk-recovery-20261221/README.md),
[cross-area local evidence](results/local-evidence-preservation-20261221/README.md),
[Orcherd Neon reports](results/orcherd-neon-20261126/README.md), and the
[Hosted Notion MCP removal receipt](results/notion-mcp-removal-20261221/README.md).
