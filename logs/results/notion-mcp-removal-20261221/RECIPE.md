# Hosted Notion MCP removal and verification recipe

Sanitized operational recipe corresponding to the 2026-12-21 removal receipt. It deliberately omits hostnames, user paths, credentials, OAuth material, and per-host report payloads.

## 1. Separate hosted Notion from Forge

Inventory both systems before changing anything. Hosted Notion uses `https://mcp.notion.com/mcp` and may appear as a curated remote plugin. The self-hosted Forge MCP is separate and must remain enabled.

Record active parent entries, aliases, generated `mcpuff/out` entries, connector objects, tool caches, and running `mcp-remote` processes. Do not alter OAuth credential stores, notes/vaults, unrelated MCP servers, marketplace catalog entries, or unrelated client providers.

## 2. Back up before editing

Use a mode-700 backup root and mode-600 copies for configuration files. Preserve the original JSON, TOML, YAML, plugin, and generated-output files before semantic editing.

## 3. Disable the source of truth

Set `enabled: false` in `mcpuff/catalog/notion.yaml` on each managed host. This prevents default generation and wiring from selecting hosted Notion while retaining the upstream URL for reconstruction.

Remove active hosted-Notion entries from supported client configurations and generated outputs. Remove only the corresponding alias, inline plugin entry, connector object, and tool-cache directory. Regenerate derived outputs through the normal `mcpuff` path where available rather than hand-editing every generated file indefinitely.

## 4. Stop only hosted-Notion processes

Terminate processes whose command and configuration clearly belong to hosted Notion. Do not stop Forge, unrelated MCP servers, or unrelated client providers. A transient browser/unit displaying the hosted-Notion OAuth page may be stopped only after confirming its ownership and start time.

## 5. Verify semantically

Repeat the inventory and require all of these:

- no active hosted-Notion parent entries, aliases, generated outputs, connector objects, or tool caches;
- no hosted-Notion `mcp-remote` processes;
- Forge references still present;
- JSON and available YAML parsing passes;
- current TOML parses with Python 3.14 `tomllib`, including hosts whose native Python is older;
- the Codex client-specific parser check passes where the executable exists, with unavailable checks recorded explicitly rather than claimed as passes.

Use semantic before/after comparisons for JSON and for TOML when `tomllib` is available. Use the documented external-parser fallback only for exact inline plugin-table removal on older Python hosts, then independently parse the resulting current TOML.

## 6. Make the removal persistent

Review and commit the targeted `agentk/configs/openclaw/openclaw.json` and `mcpuff/catalog/notion.yaml` source edits in their owning repositories, then propagate them deliberately. A verified live removal can be reintroduced by a future clean sync if those source edits remain local and uncommitted.

## Evidence boundary

The tracked receipt records the outcome and verification summary. Original scripts and per-host JSON reports remain private operational material pending an approved private-storage destination; they are not required to understand this recipe and are not published here.
