# Hosted Notion MCP removal receipt (2026-12-21)

Companion: [sanitized removal and verification recipe](RECIPE.md).

Sanitized preservation summary of the local operational receipt. Hostnames, user paths, and backup locations are intentionally omitted.

## Scope

Removed the hosted Notion MCP (`https://mcp.notion.com/mcp`) and the curated remote-plugin reference on five accessible fleet hosts. The separate self-hosted Forge MCP was explicitly preserved.

OAuth credential stores, notes/vaults, historical logs and backups, marketplace catalog entries, unrelated MCP servers, and the CodexBar Antigravity usage provider were not changed.

## Applied changes

- Removed active hosted-Notion entries from the supported Claude, Gemini/Antigravity, OpenCode, OpenClaw, Hermes, Codex, Vibe, and generated `mcpuff/out` configurations where present.
- Removed the hosted-Notion alias and disabled inline plugin entry found on two hosts.
- Set `enabled: false` in each host's `mcpuff/catalog/notion.yaml`, so default generation and wiring no longer select hosted Notion. The disabled source manifest retains the upstream URL for reconstruction.
- Backed up and removed Antigravity Notion tool-cache directories.
- Terminated eight hosted-Notion `mcp-remote` processes on one host. On another, stopped only the transient Ardia unit displaying the Notion OAuth page. No CodexBar provider was disabled.

## Backups and verification

Backup roots were mode 700 and copied configuration files mode 600. The verification script returned zero on all five hosts: no active hosted-Notion parent entries, aliases, generated outputs, connector objects, cache directories, or hosted `mcp-remote` processes remained. Forge references remained present.

JSON and available YAML parsing checks passed. Current TOML files parsed successfully with Python 3.14 `tomllib`; the one host with the Codex executable also passed its client-specific parser check. The other hosts did not have that executable, so that client-specific check was unavailable there.

The remover used semantic before/after comparisons for JSON and for TOML when `tomllib` was available. Two older-Python hosts required the documented external-parser fallback for exact inline plugin-table removal; their current TOML subsequently passed the independent Python 3.14 parse.

## Persistence caveat

The `agentk/configs/openclaw/openclaw.json` and `mcpuff/catalog/notion.yaml` edits were **local and uncommitted on each host**. Those repositories had pre-existing dirty or ahead state, so no commit or push was made. Active removal was verified at the time, but a future clean sync can reintroduce hosted Notion unless those two targeted source edits are reviewed, committed, and propagated deliberately.

## Preservation status

This tracked receipt preserves the outcome and persistence warning, and `RECIPE.md` preserves the sanitized operational procedure. The original removal scripts and per-host dry-run/apply/verification JSON reports remain private operational material pending an approved private-storage destination. No private payloads are tracked here. No credentials or secret values were included in the original reports or these sanitized documents.
