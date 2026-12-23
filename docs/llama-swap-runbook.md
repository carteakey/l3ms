# llama-swap runbook

Single-port OpenAI-compatible endpoint that hot-swaps between every model in
`llama-swap.yaml`. Replaces the 28 per-model `run-models/*.sh` scripts.

## Install

```bash
./maintenance/install-llama-swap.sh
```

Installs the latest release to `~/bin/llama-swap`. Env overrides:

- `LLAMA_SWAP_VERSION=v143` pin a specific release tag
- `LLAMA_SWAP_BIN_DIR=/usr/local/bin` choose a different install dir
- `FORCE=1` overwrite an existing binary

The script auto-detects `linux`/`darwin` and `amd64`/`arm64`. Override with
`LLAMA_SWAP_OS` / `LLAMA_SWAP_ARCH` if the detection is wrong.

`L3MS_ROOT` must resolve to this repo's root at launch time. The systemd
unit sets it to `%h/repos/l3ms` by default; override via
`systemctl --user edit llama-swap.service` (see below).

## Validate config

```bash
cd ~/repos/l3ms
L3MS_ROOT=$(pwd) ~/bin/llama-swap -config ./llama-swap.yaml -watch-config
```

`--watch-config` does a dry load and surfaces macro/env errors. Kill with Ctrl-C once
you see "listening on …".

## Run as a systemd user service

The unit uses `%h` (home) and three env vars so it runs unmodified on any
account. Defaults:

- `L3MS_ROOT=$HOME/repos/l3ms`
- `LLAMA_SWAP_BIN=$HOME/bin/llama-swap`
- `LLAMA_SWAP_LISTEN=:8080`

```bash
mkdir -p ~/.config/systemd/user
cp maintenance/systemd/llama-swap.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now llama-swap.service
journalctl --user -fu llama-swap
```

Override any of the defaults with a drop-in (no fork of the unit file):

```bash
systemctl --user edit llama-swap.service
# [Service]
# Environment=L3MS_ROOT=/srv/l3ms
# Environment=LLAMA_SWAP_BIN=/usr/local/bin/llama-swap
# Environment=LLAMA_SWAP_LISTEN=:9090
```

Stop / restart:

```bash
systemctl --user stop    llama-swap.service
systemctl --user restart llama-swap.service
```

## Maintenance mode and client pause behavior

Use `maintenance/l3ms-ctl.sh maintenance status|on|off` for a deliberate
maintenance window. This is an immediate router stop/start controller. It does
not drain active requests, pause client services, replay failed jobs, or replace
model smoke tests.

### One-time unit requirement

The unit must use `KillMode=control-group`, otherwise stopping the router can
leave a model server holding the GPU. Apply only this drop-in so existing
`L3MS_ROOT` and binary overrides remain intact:

```bash
cat > ~/.config/systemd/user/llama-swap.service.d/kill-mode.conf <<'EOF'
[Service]
KillMode=control-group
EOF
systemctl --user daemon-reload
```

`maintenance on` refuses any other effective `KillMode`. `maintenance status`
is read-only and prints the unit state, effective root, listeners, GPU compute
apps, and recent audit entries without printing the router API key.

### Window workflow

```bash
cd ~/repos/l3ms

# Read-only preflight and a no-change plan.
bash maintenance/l3ms-ctl.sh maintenance status
bash maintenance/l3ms-ctl.sh maintenance on --dry-run --reason "engine upgrade"

# First pause Lytte job production and avoid Hermes/Pi requests.
bash maintenance/l3ms-ctl.sh maintenance on --yes --reason "engine upgrade"

# Perform the upgrade here. Snapshot the effective live YAML before editing it.

bash maintenance/l3ms-ctl.sh maintenance off --yes --reason "engine upgrade complete"
bash maintenance/l3ms-ctl.sh models
bash maintenance/l3ms-ctl.sh smoke qwen4-35b-a3b
bash maintenance/l3ms-ctl.sh ui-check
```

Without `--yes`, `on` and `off` ask for interactive confirmation; a
non-interactive caller must pass `--yes`. `--dry-run` prints the lifecycle plan
without changing services or writing the audit log. Transitions and partial
failures are appended to `.local/maintenance/l3ms-ctl.log` with `outcome=ok` or
`outcome=fail`; the file is gitignored. `L3MS_MAINTENANCE_LOG` overrides that
path.

`on` verifies before reporting success that the unit is inactive and masked,
`:8080` and `:8089` are closed, and no non-desktop GPU compute process remains.
`off` refuses to start while `:8080`, `:8089`, or `:8188` is occupied, or while
a non-desktop GPU compute process is present. Listener and GPU query failures
refuse the transition rather than passing vacuously. Desktop compositors and
Ardia are ignored. `L3MS_MAINTENANCE_GPU_IGNORE` accepts additional exact
executable basenames separated by spaces, not regexes. Verify every exception
before setting it; `L3MS_MAINTENANCE_SKIP_GPU_CHECK=1` is an explicit bypass,
not a default. `L3MS_MAINTENANCE_HEALTH_TIMEOUT` sets the router health wait in
seconds (default 30).

Retrying `on` while the unit is already inactive and masked runs the same
listener and GPU verification; the mask alone never counts as success. If `off`
finds the unit already active and unmasked, it still requires `/health` before
returning success. `reset-failed` is best-effort: a failure is recorded as
`reset_failed=1` and start is still attempted.

The unit can serve a deployment root such as `~/services/l3ms` instead of this
checkout. `maintenance status` reports the effective `L3MS_ROOT`. Copy edited
YAML to that root after snapshotting it. Do not run a deploy helper that
restarts llama-swap while the unit is masked.

### Client pause and recovery contract

| Client | Before `on` | After `off` |
| --- | --- | --- |
| **Lytte** | Pause ambient and batch job production. The router controller cannot do this for you. | New LLM calls recover immediately. Embeddings recover after their 60-second unavailable backoff; day digests retry on their 15-minute sweep. Failed ambient/batch jobs and failed ASR requests are not replayed; use Lytte's reprocess/retry paths. An explicitly configured cloud fallback can still be attempted while local inference is down. Failed-job self-healing belongs in the Lytte repo, not this controller. |
| **Hermes on FX505** | Avoid sending messages when a quiet window is required. | Gateway and dashboard normally need no restart. New turns re-walk the provider chain; the active turn can retry, fail, or fail over. Provider cooldowns can delay reuse of a specific route. |
| **Pi Coding Agent** | Avoid submitting prompts. There is no Pi daemon for this tool to pause. | With the current settings, one turn retries for about 4.5 minutes. If that budget is exhausted, resend the prompt after recovery; no restart is needed. |
| **L3MS dashboard and TUI** | No client pause is required. | The dashboard recovers on a later snapshot. Refresh or retry TUI operations manually. |
| **Other HTTP clients** | Check for queues, circuit breakers, and cloud fallbacks. | New stateless requests generally recover. Queued or failed work needs its own retry policy. |

Stopping and masking the router does not stop clients from polling, so
connection-refused logs during the window are expected. `off` waits only for
router `/health`; model preload and client-specific recovery still require the
verification steps above.

### Failure semantics

- If `on` stops the unit but masking, listener verification, or GPU verification
  fails, it returns nonzero and records the partial state. A completed mask
  remains in place; a failed mask can leave the unit able to auto-start at the
  next login. Inspect `maintenance status` before retrying. Retrying runs the
  verification again rather than bypassing it; the tool does not improvise a
  restart or print a success message.
- If `off` fails to unmask, it returns nonzero without starting. If start or
  `/health` fails after unmask, it attempts to stop and re-mask the unit to
  restore the maintenance state. If that rollback also fails, it returns
  nonzero with an explicit warning that the unit may auto-start at the next
  login. Read `journalctl --user -u llama-swap.service` and `maintenance status`
  before retrying.
- The controller does not hunt down unrelated or orphaned PIDs. Rollback only
  stops and masks the router unit. Use `ss`, `ps`, and `nvidia-smi` to identify
  any remaining exact PID, then stop that PID deliberately. GPU rows are
  sanitized to PID, executable basename, and memory so process arguments are
  not copied into terminal output or the audit log.

## Using it

List every model (including aliases):

```bash
curl -s http://localhost:8080/v1/models | jq '.data[].id'
```

Chat with the production default (warm after startup preload):

```bash
curl -s http://localhost:8080/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{
    "model": "gpt-oss-120b",
    "messages": [{"role":"user","content":"say hi"}]
  }'
```

Switch reasoning effort on gpt-oss without restarting (aliases are created
automatically from `setParamsByID` keys):

```bash
curl -s http://localhost:8080/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"gpt-oss-120b:low", "messages":[...]}'
```

Hot-swap to another model (evicts the current one, loads the new one):

```bash
curl -s http://localhost:8080/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"qwen3-coder-next", "messages":[...]}'
```

Manually load / unload:

```bash
curl http://localhost:8080/upstream/qwen3-coder-next/health
curl -X POST http://localhost:8080/api/models/unload/qwen3-coder-next
```

These are side-effectful native controls for the pinned v247 router and a
llama-server backend. The health request can start/swap the model; it is not a
read-only idle probe. The unsuffixed `/api/models/unload` unloads **all** models,
not a model named in a JSON body. Neither acknowledgment proves GPU release.
Do not automatically repeat an action whose outcome is uncertain.
See the [pinned routes](https://github.com/mostlygeek/llama-swap/blob/40027d62fdc0cf08131973c02db2d4a7de172df1/internal/server/server.go).

## Adding a new model

1. Append a new entry under `models:` in `llama-swap.yaml`. Minimum fields:
   `cmd:` (using `${PORT}` for the upstream port) and a unique key.
2. Reuse the existing macros (`${llama_server}`, `${chat_template}`,
   `${cpu_range}`) so per-host paths stay in one place.
3. Add `env:` if the model needs a runtime-specific toggle such as `GGML_CUDA_GRAPH_OPT`
   overrides.
4. Restart: `systemctl --user restart llama-swap.service`.
5. Verify: `curl -s http://localhost:8080/v1/models | jq '.data[].id'`.

## Embeddings

`nomic-embed-text-v1.5` is served through the same authenticated llama-swap
endpoint as chat models. It is not preloaded: the first embeddings request
starts it automatically, and its per-model `ttl: 300` unloads it after five
minutes without a request.

Install the F16 GGUF at:

```text
/mnt/lab/models/nomic-ai/nomic-embed-text-v1.5-GGUF/nomic-embed-text-v1.5.f16.gguf
```

The disabled downloader profile can be invoked directly without enabling any
other configured downloads:

```bash
./model_downloader/download_hf_model.py \
  --repo-id nomic-ai/nomic-embed-text-v1.5-GGUF \
  --allow-patterns 'nomic-embed-text-v1.5.f16.gguf' \
  --local-dir /mnt/lab/models/nomic-ai/nomic-embed-text-v1.5-GGUF
```

Nomic requires task prefixes. Use `search_document: ` when building an index
and `search_query: ` for search input. It returns normalized 768-dimensional
vectors, so changing to or from another embedding model requires a complete
index rebuild.

Verify on the serving host (include the configured bearer token):

```bash
curl -s http://localhost:8080/v1/embeddings \
  -H "Authorization: Bearer $LLAMA_SWAP_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"model":"nomic-embed-text-v1.5","input":["search_query: thoughtful science fiction"]}' \
  | jq '{model, dimensions: (.data[0].embedding | length)}'
```

Use `/running` to inspect the active model. To test unloading without waiting
for the TTL, use `POST /api/models/unload/nomic-embed-text-v1.5`.

## Ports

- `8080` — llama-swap listener (client-facing OpenAI endpoint)
- `10001+` — per-model upstream ports (auto-assigned via `startPort`)

If you previously had the L3MS TUI Chat tab pointed at `http://<host>:8001`,
update it to `http://<host>:8080/v1`.

## Troubleshooting

- **"env macro not set: L3MS_ROOT"** — export `L3MS_ROOT` or start via
  systemd (the unit sets it).
- **"model file not found"** — the per-model path in `cmd:` is absolute; a
  missing mount (`/mnt/lab/models`) is the usual cause.
- **ik_llama / puzzle / sarvam builds missing** — those models reference
  `${ik_server}`, `${puzzle_server}`, `${sarvam_server}`. Build them via
  `maintenance/experimental/build-ik-llama-cpp.sh`, `maintenance/archive/build-gpt-oss-puzzle-llama-cpp.sh`,
  `maintenance/archive/build-sarvam-llama-cpp.sh` respectively.
- **Model stays loaded forever** — `globalTTL: 600` unloads after 10 min
  idle. Pin with `ttl: 0` per-model; evict now via `/models/unload`.
- **Concurrent models** — the default is single-model swap (LRU). To allow
  concurrent small+vision models, add a `matrix:` block (see
  `configuration.md`).
