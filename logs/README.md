# logs/ policy

Text evidence stays tracked: `.log`, `.json`, `.jsonl`, and `.md` files under
`logs/` are the bench and eval record, so keep committing them.

Large binary artifacts are ignored for new files only: `logs/**/*.bin` and
`logs/**/*.png` match `.gitignore`. Already-tracked `.bin`/`.png` files (expert
profiles and eval cards) stay tracked; nothing was removed from history. If a
new binary is genuine evidence, force-add it deliberately (`git add -f <path>`)
and say why in the commit message.
