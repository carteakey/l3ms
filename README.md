# L3MS

`L3MS` (Local **M**ulti**M**odal**M**odel Stack) is a keyboard-first homelab inference stack and systems-engineering workbench. It runs frontier MoE models at interactive speeds (up to 218.2 tok/s sampled decode on the primary tier) on a single consumer GPU (RTX 4070 12 GB + i5-12600K + 64 GB DDR5) by pairing NVMe-streamed PLE tables, dynamic expert caching and custom Ada `sm_89` CUDA kernels.

```text
    __        _____       __  ___       _____
   / /       |__  /      /  |/  /      / ___/
  / /         /_ <      / /|_/ /       \__ \ 
 / /___     ___/ /     / /  / /       ___/ / 
/_____/    /____/      /_/  /_/       /____/  
```

`L` = Local · `3M` = **M**ulti**M**odal**M**odel · `S` = Stack

Language · Media · Decisions

---

## What is L3MS?

L3MS unifies three operational lanes under a single router ([`llama-swap`](llama-swap.yaml)) and an interactive Rust workbench ([`src/`](src/)):

1. **Language (Strata / adastrata & `llama.cpp`)**:
   **Qwen4-35B-A3B** is the primary daily driver and startup preload (**218.2 t/s** sampled / **240.0 t/s** greedy decode, [measurement record](logs/results/qwen4-iq3xxs-kld-20261211/README.md)), alongside **Qwen3.8-Flash-Next** deep reasoning (**76.3–76.7 t/s**), **Inkling 2 Mini** fast coding/vision (**113.0 t/s**, [sweeps & shootout](docs/inkling-2-mini-optimization.md)) and **Gemma 4 26B QAT + MTP** vision ([sampled and image tests](docs/gemma-4-26b-internal.md)), with `llama.cpp` fallback tiers and always-on CPU E-core utilities (embeddings, 2B triage, Kokoro TTS). See the [served-tier table](#served-language-tiers) below.
2. **Media**:
   Orchestrates ComfyUI image/video pipelines and audio.cpp speech/music models through router-managed GPU eviction, preventing VRAM collisions with resident language models.
3. **Decisions**:
   Hosts non-causal, typed System One decision models (`vllm-d3-flash`, `cloudflare-clef-flash`) via raw ubatch execution. On RTX 4070, these 9B decision models run in **~65–110 ms** for warm text requests (sub-10 ms decision latency requires ≤2B models).
4. **Empirical Benchmarking & Self-Tuning**:
   Houses automated dark testing harnesses ([`bench-models/`](bench-models/)), system frontmatter logging, paired A/B ladders, and the [Strata Tuning Matrix](docs/strata-tuning-matrix.md) to evaluate runtime switches against strict identity and quality gates.

Everything is supervised via a fast, keyboard-driven Rust TUI with over 770 unit tests, live process telemetry, and zero-downtime router reloading.

![L3MS Overview: router state, speed, prefill, VRAM, memory and recent requests](docs/screenshots/l3ms-overview-live.png)

| Chat | Usage |
|---|---|
| ![Chat: one-line header with settings and context used](docs/screenshots/l3ms-chat.png) | ![Usage: requests, tokens, speed and busy time per model and day](docs/screenshots/l3ms-usage.png) |

Also: the [Jobs list](docs/screenshots/l3ms-jobs-ops.png), and Overview on a plain Linux console in [ASCII mode](docs/screenshots/l3ms-overview-ascii.png).

## App Description

L3MS is built for developers who want script-first control with better ergonomics:

- Manage model download configs with validation and version history
- Run and bench llama.cpp models from curated script folders
- Browse local GGUF inventories with size, quantization, and metadata details
- Edit run/bench scripts in-place with snapshot restore
- Track live process output and runtime resource usage while a model is running
- Use either a full TUI or interactive CLI commands (`--run`, `--bench`)

## Public Dashboard

The [L3MS profile dashboard](https://l3ms.carteakey.dev) publishes the active
12 GB homelab configurations, measured generation throughput, task-level MTP
comparisons, and the reasons older profiles were retired.

Open any served profile to get a portable `llama-server` command generated
from `llama-swap.yaml`. Public commands replace local model paths with shell
variables and bind to `127.0.0.1` by default.

## Install

The active Rust port uses the pinned toolchain in `rust-toolchain.toml`:

```bash
rustup show
cargo build --release --locked
```

### Five-minute offline exploration

Nothing in this path needs a GPU, llama-swap, model weights or any KPC path;
it only reads the manifests committed at the repository root:

```bash
cargo build --release --locked
./target/release/l3ms --list stack                  # three-lane manifest catalog
./target/release/l3ms --quickstart                  # printed quick-start
cargo run --release --locked                        # full TUI
```

`--list stack` reports `language:`, `media:` and `decisions:` profile IDs. The
`manifest-only` label means a profile is declared, not that its weights,
dependencies or service are ready.

Downloads continue to use the repository's Python compatibility boundary.
Install that dependency into the repository virtual environment so the Rust
TUI can discover it automatically:

```bash
python3 -m venv .venv
.venv/bin/python3 -m pip install -r requirements-downloader.txt
```

Set `L3MS_DOWNLOADER_PYTHON` to another Python executable when the dependency
lives elsewhere.

## Start TUI

Portable (any Linux box with the Rust toolchain):

```bash
cargo run --release --locked
# or: ./target/release/l3ms
```

KPC-specific deployment: on the KPC test machine, run the deployed checkout
with its existing llama-swap service configuration:

```bash
./maintenance/run-l3ms-kpc.sh --list run
```

The script derives the service port, API key, Rust toolchain environment and
downloader Python interpreter; arguments pass through to the Rust binary.
Only this script, the `/mnt/dev/models` weight tree and the `maintenance/systemd/`
user units are KPC-specific; everything else in this README runs anywhere.

## Three inference lanes

Language · Media · Decisions

Their guides:

- [Language: Strata Lean (Qwen3.8-Flash-Next)](docs/strata-lean.md)
- [Language: PolyStrata (Inkling 2 Mini)](docs/inkling-2-mini-optimization.md)
- [Stack Audit & Two-Tier Architecture](docs/stack-audit-and-redesign-2026-11-26.md)
- [Media models](docs/media-models.md)
- [Decision models](docs/decision-toolkit.md)

Setup scripts are in `maintenance/`, runtime manifests are `media-runtimes.json`
and `decision-runtimes.json`, and model-specific wrappers are in `media-models/`
and `decision-models/`.

### Served language tiers

Every row matches [`llama-swap.yaml`](llama-swap.yaml) and its linked
measurement record; values not captured in the same run read `not recorded`.
VRAM is peak resident usage on the 12 GB card, and the mutually exclusive GPU
profiles hot-swap on one fixed inference port (`8089`) so the engine Web UI is
always reachable.

**Strata tiers** — lean Ada `sm_89` engines. The Qwen4 rows run `vendor/strata-q4-next`
(Strata 0.1.78 control + 0.1.77 `q4_lite`) and `vendor/strata-q4` (Strata 0.1.74);
all remaining rows are built from [`carteakey/adastrata`](https://github.com/carteakey/adastrata):

| Profile | Role | Engine | Quant | Context | Decode (t/s) | Prefill (t/s) | VRAM | Record |
|---|---|---|---|---|---|---|---|---|
| `qwen4-35b-a3b` (startup preload) | Primary daily driver | `strata-q4-next` | GSQ-RCO-IQ3_XXS + Q8_0 PLE, DFlash 2 | 256k K8V4 | 218.2 sampled / 240.0 greedy | 3,443 pp8k / 3,527 pp16k | 11.0 GB | [KLD + speed logs](logs/results/qwen4-iq3xxs-kld-20261211/README.md) |
| `qwen38-flash-next-plat` | Frontier deep reasoning | `adastrata` (`strata`) | UD-IQ2_XS + Q8_0 PLE (NVMe-streamed) | 128k | 76.3–76.7 serving A/B; 73.0 in the [tuning matrix](docs/strata-tuning-matrix.md) HC_Q8 row | 1,231 pp2k / 1,784 pp8k / 1,849 pp32k | 11.6 GB | [tuning matrix](docs/strata-tuning-matrix.md) |
| `qwen38-flash-next-plat-vision` | Deep reasoning + vision | `adastrata` (`strata`) | UD-IQ2_XS + Q8_0 PLE + mmproj-F16 | 128k | 58.0 | 1,800 | 11.6 GB | [bench](bench-models/bench_strata_long_horizon.py) |
| `inkling-2-mini` | Fast coding, prose & vision | `adastrata` (`strata-poly`) | GSQ-RCO IQ3_S + DFlash 2 Q8_0 | 256k elastic FP8 | 113.0 re-slice A/B; 109.6 fresh / 112.5 edits on the poly.6 cut | 2,379 pp2k / 2,477 pp8k | 11.7 GB | [sweeps & shootout](docs/inkling-2-mini-optimization.md) |

**llama.cpp tiers** (`vendor/llama.cpp-master`):

| Profile | Role | Quant | Context | Decode (t/s) | Prefill (t/s) | VRAM | Record |
|---|---|---|---|---|---|---|---|
| `gemma-4-26b-qat-mtp` | Vision and chat, F16 KV | UD-Q4_K_XL (QAT) + mmproj-BF16 | 128k | 66.4–66.7 sampled | not recorded | 10.8 GB | [Sampled comparison](logs/results/q4-switch-20261226/README.md) |
| `gemma-4-26b-qat` | Q8 KV comparison, failed quality check | UD-Q4_K_XL (QAT) + mmproj-BF16 | 128k | 74.5 sampled | not recorded | 10.5 GB | [Sampled comparison](logs/results/q4-switch-20261226/README.md) |
| `humanizer-12b` | Prose rewriting | Q6_K | 8k | 29.4 | 560 | 10.5 GB | [bench](bench-models/bench-llama-humanizer.sh) |

Profiles retired on 2026-12-23 are kept as a record in
[docs/.archive/retired-2026-12-23](docs/.archive/retired-2026-12-23/README.md); the dashboard publishes the
served profiles with portable commands at
[l3ms.carteakey.dev](https://l3ms.carteakey.dev). Historical redesign context:
[2026-11-26 Stack Audit & Redesign](docs/stack-audit-and-redesign-2026-11-26.md).

List the three native manifest catalogs without starting a model or contacting
llama-swap:

```bash
l3ms --list stack
```

This reports `language:`, `media:`, and `decisions:` profile IDs. Its
`manifest-only` label means a profile is declared, not that its weights,
dependencies, or service are ready. Both manifests live at the repository root.

### Stack language chat

Select a language chat profile in the sidebar and press `Enter` (or `f`): L3MS
selects that exact advertised model and opens the Chat view, preserving your draft
and conversation. If Chat is not connected yet it first lists the router's models
(`GET /v1/models`); it never sends a prompt or loads a model by itself.
Missing/disabled models, a pending connection or active work are refused rather
than choosing a default.

This uses the current committed Chat connection, not an uncommitted endpoint
draft, and needs no coordinator socket. Chat keeps its existing streaming,
history and cancellation behavior. The duplicate raw-turn coordinator chat form
is retired; embedding profiles use the direct batch form below.

### Direct embedding batches (Linux)

For an installed embedding profile served by your configured endpoint:

```bash
LLAMA_SWAP_URL=http://localhost:8080 l3ms --run-profile language:your-embedding-profile --task embeddings --input /path/to/batch.json --task-timeout-ms 30000
```

Input is strictly `{"input":["first text","second text"]}` (up to 128 nonempty
texts, a 1 MiB input file and the native field/aggregate limits). No output
directory is accepted. Stdout contains `vectors` and native `usage`, with a
4 MiB JSON cap. `LLAMA_SWAP_API_KEY` supplies optional CLI authentication.
No runtime is installed or service managed; the existing endpoint may load or
swap models normally in response to the explicit request.

In the sidebar, select an embedding profile, press `f`, enter a text-batch
JSON array and run with `Ctrl+Enter`. Connect Chat first: embeddings reuse its
committed endpoint and captured credentials, require the exact enabled
advertised model, and need no coordinator socket or caller ID. History stores
metadata only; vectors/usage stay in the private in-memory result panel.

Cancellation after HTTP dispatch does not prove the server stopped. Unconfirmed
completion closes foreground admission and blocks overlapping Chat sends;
inspect the endpoint before continuing. There is no automatic replay or GPU
release claim. HTTP/IPC acceptance remains pending in the restricted session;
see [migration status](docs/migration/status.md).

### Shared ComfyUI workflows (Linux)

Use an already configured ComfyUI server with the pinned toolkit's canonical
client job IDs and atomic per-job cancellation contract. Stock servers without
that contract are not supported by this foreground path. After verifying the
server, explicitly set `L3MS_COMFY_SCOPED_JOBS=1`; this asserts compatibility,
not GPU ownership. By default the CLI uses `LLAMA_SWAP_URL/comfyui` and
`LLAMA_SWAP_API_KEY`; the TUI uses its confirmed Chat connection. Setting the
legacy `L2M2_COMFY_URL` env alias selects a separate ComfyUI server and receives only
`L3MS_COMFY_API_KEY`, never the router key.

The toolkit setup pin (`20b46065`) implements this contract natively; no custom
server patch is required. Its generated job snapshots pass the adapter parser
checks. This does not verify the version or behavior of a running endpoint.
A cancelled pending job is removed without terminal history, so it can remain
unconfirmed here even when the server acknowledges cancellation.

```bash
L3MS_COMFY_SCOPED_JOBS=1 l3ms --run-profile media:your-comfy-profile --task image --input /path/to/workflow.json --output-dir /path/to/private-empty-directory
```

Input is `{"graph":{...}}` containing a native API workflow, not a UI export.
The selected profile must declare the image/video/music task and ComfyUI runtime.
LTX and YuE2 use this same path; start with the bundled
[workflow recipes and model requirements](docs/comfyui-ltx-yue2.md).
The output directory must already exist, be empty, owned by you and mode `0700`.
Stack `f` uses the same graph form and foreground worker, with a fresh private
output directory; history stores job metadata and relative artifact references,
not the graph or credentials.

A fresh native job ID is recorded before the single submission. Cancellation
uses that exact job only; an acknowledgement or missing job is not proof of
completion. Ambiguous completion blocks further foreground work: inspect the
native job before continuing, never automatically resubmit. Completed output
files are downloaded privately with count/size/type checks, not opened or executed.
Terminal job state does **not** unload GPU models or fence other engine clients.
You remain responsible for server setup and GPU availability; no services are
started or stopped. Live transport/media acceptance remains pending.

### Router-native decisions (Linux, live acceptance pending)

The preferred new local candidates are `decisions:vllm-d3-flash` and
`decisions:cloudflare-clef-flash`. They use the existing authenticated llama-swap
connection, not a separate decision environment or daemon. See
[native decision routing](docs/decision-models-cli.md) for CLI/form usage. These calls
can evict a loaded language model; use a quiet window. CLI and form inputs accept
optional bounded image data-URL arrays; there is no image-file picker or upload
service. Automatic restoration and LLM tool continuation remain unverified.
Nagi CPU stays available as a separate option below.

### Direct CPU decisions (Linux)

Run a prepared local Nagi/Laya CPU profile without a daemon or socket:

```bash
l3ms --run-profile decisions:nagi-smol-cpu --task decision --input /path/to/input.json --task-timeout-ms 120000
```

The input is native JSON with exactly `state` and `questions` at the top level,
for example:

```json
{"state":{"ready":true},"questions":{"route":{"type":"choice","criteria":{"accept":"The worker is ready.","reject":"The worker is not ready."}}}}
```

Install the [decision toolkit runtime](docs/decision-toolkit.md) and model weights
first; this command does not download them, start services, or fall back from
CUDA to CPU. It returns native `answers` and optional `native_latency_ns` and
`native_usage`. Input files are bounded to 1 MiB; Ctrl-C and the task timeout
cancel the owned process group. Results are sensitive: stdout is intentional
output, not a shared log. Declared CUDA decisions, speech and supported native
media scripts use the same foreground owner with an
[explicit GPU window](docs/native-gpu-workflows.md); prepared engines and real
GPU/handoff acceptance are still required. Unsupported tasks refuse, never fall
back or simulate answers.

In the TUI, select a supported CPU decision profile in the sidebar, press `f`, choose `decision`, fill the native fields and press `Ctrl+Enter`.
Press `c` to cancel; the job stays busy until cleanup is confirmed. History stores
metadata only, while native answers stay in the in-memory result panel.

### Hosted decisions (Linux, live acceptance pending)

Prepare the [TypeSafe SDK runtime](docs/decision-toolkit.md#prepare-the-hosted-typesafe-runtime)
first. It is separate from the local Nagi environment; alternatively configure
`L3MS_HOSTED_DECISIONS_PYTHON` with an absolute, prepared Python executable.
Provide `TYPESAFE_API_KEY` through the environment, never argv or committed files.
Both `decisions:systemone` and `decisions:jev-api` use TypeSafe's System One API
with `jev-latest`, not an OpenRouter adapter.

```sh
l3ms --run-profile decisions:systemone --task decision --input /path/to/state-and-questions.json --task-timeout-ms 15000
```

Input/output use the same native `state`/`questions`, answers, latency and usage
shape as local decisions; no output directory is accepted. Stack `f` uses the
same foreground worker without a caller ID or coordinator. Submission is explicit:
hosted inference sends those inputs to your configured provider and can incur costs.
Only metadata enters history, not questions or answers.

This path disables SDK retries and SDK payload logging. A stopped child does not
prove that the provider cancelled; any post-spawn failure stays remotely unknown,
closes foreground admission and is never replayed automatically. Chat is also
blocked while foreground native work is active/unconfirmed. Actual SDK/CLI checks
have used only offline mock transport, not a paid provider or live cancellation.

### Direct CPU speech (Linux)

With an installed CPU-capable audio.cpp runtime and cached Breeze weights:

```bash
mkdir -m 700 /absolute/path/to/new-speech-output
l3ms --run-profile media:breeze-tts-2-cpu --task tts --input /path/to/speech.json --output-dir /absolute/path/to/new-speech-output --task-timeout-ms 120000
```

Standard input is `{"text":"Hello."}` (at most 1 MiB). The output directory must
already exist, be private and owned by you, and contain no prior result files.
The command returns JSON with `mode`, and validated `artifacts` containing
absolute `path` and `native_kind`; it does not stream audio bytes.
For offline voice design, use `--task design` with strictly
`{"text":"Hello.","instruction":"Speak gently with a calm low voice."}`.
Instruction is required for design and not accepted by standard TTS.
For cloning, use `--task clon` with
`{"text":"Hello.","voice_reference":"/absolute/reference.wav","reference_text":"The reference transcript."}`.
Reference audio and a nonempty transcript are required. For completed streaming
chunks, use `--task tts` with `{"text":"Hello.","mode":"streaming"}`; `offline`
is the default. The final WAV and chunk paths arrive after completion, not as
live playback. CUDA profiles/script defaults are unchanged.

In the sidebar, select `breeze-tts-2-cpu`, press `f`, choose `tts`, enter
text, choose `tts`, `design` or `clon`, and press `Ctrl+Enter`. TTS selects offline
or streaming; design shows instruction; cloning shows reference audio/transcript.
Hidden retained fields are not sent when switching tasks.
The same foreground owner handles execution,
cancellation (`c`) and results; the TUI allocates a fresh private output directory
under its data root. History stores metadata and relative artifact references,
not text or audio bytes. See [real CPU speech evidence](docs/migration/direct-speech-acceptance.md).

### Native tasks and routed engines

Shared-engine speech, images, music, video, embeddings, language and decisions
go through llama-swap:
`l3ms --run-profile media:breeze-tts-2` calls its `/audiocpp/` route, and Breeze
TTS (`audiocpp_auto`) and ComfyUI (`comfyui_auto`) are declared in
`llama-swap.yaml`, so the router swaps them like any model; see
[media through llama-swap](docs/migration/media-through-llama-swap.md). The
earlier coordinator, its retained-ID `--coordinator-*`/`--request-*` commands and
the resident pause/restore handoff were removed; there is nothing to observe by
request ID.

HeartMuLa music and H3 audio also use `/audiocpp/v1/tasks/run` on this branch;
their real-model acceptance is still pending. LTX and YuE2 share ComfyUI; no
separate workbench Python runtimes are needed. See [remaining gates](TODO.md).

In the sidebar or the Model view (`F1`), `f` opens Chat or a typed native task
form and `c` cancels the active foreground task. CPU-local decisions use `--run-profile` or
the form directly, without a daemon; see
[native CPU workflows](docs/cpu-native-workflows.md). Scripts that llama-swap
cannot host (Blender headless work) run in an
[explicit operator-managed idle GPU window](docs/native-gpu-workflows.md), never
by taking over the live service. Native output is sensitive and should not enter
shared logs.

Show quick-start instructions without opening TUI:

```bash
cargo run --locked -- --quickstart
```

## Interactive CLI Modes

List llama-swap models and benchmark entry points:

```bash
l3ms --list stack all
```

Inspect benchmark history and compare two result files without opening the
TUI:

```bash
l3ms --list stack results
cargo run --locked -- --compare-results bench-results/left.md bench-results/right.md
```

Saved Chat system prompts live under `~/.l3ms/prompts/` and can be listed with
`--list prompts` (the Chat tab's `l` action opens the same picker). Operator
settings and non-secret profile bundles use `--settings`,
`--export-profile DIRECTORY`, and `--import-profile DIRECTORY`.

Interactively select and load a llama-swap model:

```bash
cargo run --locked -- --run
```

Interactively run a bench script:

```bash
cargo run --locked -- --bench
```

Filter the bench picker and pass extra arguments without reparsing them through
a shell:

```bash
cargo run --locked -- --bench qwen --extra "--ctx-size 32768"
```

## Rust Migration Status

The Rust `0.7.0` foundation now covers the llama-swap run/list CLI, benchmark
execution, typed stores, atomic snapshots, authenticated Chat endpoint
connect/detect, independent Chat model selection, cancellable streaming, runtime
telemetry, and a keyboard-first seven-view Ratatui workbench with a searchable
command palette. Jobs and chat sessions now persist through the compatible
legacy formats. The GGUF view uses bounded metadata parsing with recursive
inventory, filtering, deterministic sorting, detailed metadata, and per-file
warnings.
Bench and maintenance now have inline UTF-8 script editors with dirty guards
and snapshot save/reload/restore. The Download view exposes the legacy JSON
fields, runtime speed controls, model CRUD, strict validation, atomic snapshots,
dedicated output, responsive narrow-terminal rendering, and supervised
selected/enabled launches. Each launch first runs a bounded, cancellable,
cache-aware size and disk-space preflight off the rendering thread. The Python
downloader remains the download implementation behind a portable, shell-free
Rust command boundary.

Run `maintenance/check-serve-bench-drift.sh` after changing serving or bench
flags. It reports drift in `-ngl` and tensor override flags without rewriting
either source file. New bench work can start from
`bench-models/templates/bench-script.sh`; named preset conventions are
documented in `bench-models/presets/README.md`.

The privileged KPC slow-TG comparison is documented in
[`docs/slow-tg-investigation.md`](docs/slow-tg-investigation.md). Platform and
WebAssembly boundaries are recorded in
[`docs/platform-portability.md`](docs/platform-portability.md).

The port remains a work in progress. These implemented slices do not yet imply
full legacy parity, complete live smoke coverage, or a fully green verification
matrix.

The Python TUI remains available during the parity period:

```bash
python3 -m pip install -r requirements-tui.txt -r requirements-downloader.txt
python3 l3ms.py
```

The TUI feature and key list below describes the shared target surface. In the
Rust binary, `?` opens contextual help and `Ctrl+P` opens the executable command
palette. See [ARCHITECTURE.md](ARCHITECTURE.md) for the compatibility boundary
and the open issues on `carteakey/l3ms` (mirrored in [TODO.md](TODO.md)) for the
authoritative remaining-work checklist.

## TUI Scope

The workbench is one frame (see [workbench design](docs/workbench-design.md)):

- **Toolbar** (top row): the utilities as buttons, pressed from the sidebar with
  their key: `R` reload router, `b` bench, `t` tune, `d` download, `h` system.
  Reload router and Tune are shown dim until they are built.
- **Sidebar**: the **Models** section lists every manifest profile by lane
  (language, media, decisions) with a router state dot (`●` loaded, `◐` loading,
  `○` unloaded, `·` not listed by the router) and a detail line (tasks and the
  newest bench decode rate whose GGUF path matches the entry, or "not benched";
  when entries share a GGUF the bench key must name the entry). On launch the
  resident model is selected.
  Entries marked `unlisted: true` in `llama-swap.yaml` (aliases) are hidden like
  the router hides them. The **Jobs** section lists runs newest first.
  Rows take one line (the bench rate right-aligned); the selected row adds a
  detail line. Entries with their own `proxy:` (ComfyUI, audio.cpp) are listed
  under `engines`, and media profiles show their engine's state.
- **Model view** (`F1`): the selected profile's yaml name and description, server
  build (the `vendor/` checkout behind its macro), GGUF file and size, notable
  flags, idle TTL, tasks and matching bench runs.
- **Pane**: the current view. `F1`–`F9` (or `Alt+1`–`Alt+9`) open Model, Chat,
  Jobs, Bench, Download, Model files, Maintenance, System and Log.
- **Message line**: the latest status and the keys for where focus is.
- **Status bar**: resident model, VRAM and RAM gauges, CPU, the fullest of
  `/home`, `/mnt/dev` and the models root, CPU governor and router endpoint.
  Readings turn amber or red at the thresholds in `src/ui/statusbar.rs`.

Below 100 columns the sidebar and the pane share the body: whichever has focus
is shown. The views keep their earlier behaviour: Download (config editing,
preflight, snapshots), Model files (GGUF scan and metadata), Chat (endpoint,
streaming, sessions, prompt library), Bench and Maintenance (script lists with
an editor and per-script snapshots in `.toolkit/script_versions/`), Jobs (stop,
retry, clear), System (GPU, memory and SSD spill detail) and Log (activity).

Download output parses Hugging Face progress lines when available and displays
an ETA beside the disk-space status; the preflight estimate remains the source
of truth for total and remaining bytes when progress callbacks are unavailable.
Saving a bench or maintenance script runs `shellcheck` when installed and
retains warnings in the activity log without blocking a safe snapshot save.

## Keyboard-first Controls

Global:

- `Tab` / `Shift+Tab`: move focus between the sidebar and the pane (in the
  Download view `Tab` moves between its fields; `Esc` on its table returns to
  the sidebar)
- `Ctrl+P`: command palette (every command, current view first)
- `?`: key binding help
- `F1`–`F9` / `Alt+1`–`Alt+9`: Model, Chat, Jobs, Bench, Download, Model files,
  Maintenance, System, Log
- `Alt+←` / `Alt+→`: previous / next view

Sidebar:

- `j` / `k` or `↓` / `↑`: move in the current section
- `[` / `]`: previous / next section; `Space`: collapse or expand it
- `Enter` / `f`: open the selected model (Chat for a language chat profile, the
  task form otherwise) or the selected job; it never loads a model
- `L`: load the selected model; the first press names the model it would evict,
  the second confirms, any other key cancels
- `U`: unload the resident model
- `/`: filter models by id or name (`Esc` clears)
- `r`: refresh manifests, router state and bench rates
- `c`: cancel the active foreground task
- `R`, `b`, `t`, `d`, `h`: toolbar buttons

Bench view:

- `/` or `Ctrl+F`: filter bench scripts; `Ctrl+J`: back to the list
- `Enter` / `r` / `Ctrl+R`: run the selected script; `s` / `Ctrl+S`: stop it
- `Ctrl+U`: edit the script; `Alt+P` save, `Alt+O` reload (twice discards
  dirty edits), `Alt+V` choose or restore a snapshot

Download view:

- `Alt+T`: focus models table
- `Alt+I`: focus model editor
- `Alt+O`: load config
- `Alt+W`: save config
- `Alt+V`: validate config
- `Alt+R`: choose or restore a config snapshot
- `Alt+N`: add model
- `Alt+A`: apply model edit
- `Alt+K`: delete selected model
- `Alt+D`: download selected model
- `Alt+E`: download enabled models
- `Alt+Y`: clear download log
- `Esc`: cancel a pending download preflight

Chat view:

- `e`: edit the endpoint draft
- `Ctrl+G`: connect to the draft endpoint and refresh its model list
- `Ctrl+B`: detect a local llama-server and connect to it
- `r`: refresh models on the committed Chat endpoint
- `↑` / `↓` or `k` / `j`: choose the Chat model
- `i` / `Enter`: focus the message composer
- `Esc`: stop an active response, or leave the current Chat editor
- `Ctrl+X` / `x`: clear the transcript and stop an active response
- `Alt+S`: save the current session
- `o`: browse saved sessions

Maintenance view:

- `Ctrl+U`: focus or leave the script editor
- `Ctrl+R` / `Enter`: run selected maintenance script
- `Ctrl+S`: stop the active script
- `Alt+P`: save edited script with a snapshot
- `Alt+O`: reload selected script (`Alt+O` twice discards dirty edits)
- `Alt+V`: choose or restore a script snapshot
- `Ctrl+L`: clear activity output

Model files view:

- `Alt+R`: scan selected GGUF directory
- `Alt+G`: focus directory path input
- `Alt+J`: focus GGUF table

Log view: `c` clears the activity log.

## Project Layout

- `model_downloader/`: Hugging Face downloader + model config
- `llama-swap.yaml`: single source of truth for servable models (see `docs/llama-swap-runbook.md`)
- `bench-models/`: supported `bench-*.sh` benchmark entry points and shared helpers (experimental one-offs in `bench-models/experimental/`, retired models in `bench-models/archive/`)
- `maintenance/`: supported operational/CI scripts (`maintenance/scripts-manifest.json` classifies supported vs `experimental/` vs `archive/`)
- `maintenance/systemd/`: user service units (including `llama-swap.service` and `nanobot-gateway.service`)
- `src/`: Rust CLI, llama-swap client, stores, process supervisor, and Ratatui app
- `Cargo.toml` / `Cargo.lock`: Rust package and locked dependency graph
- `requirements-downloader.txt`: Python Hugging Face downloader dependency
- `l3ms/`: legacy Python TUI and stores retained during parity work
- `l3ms.py`: legacy Python launcher
- `ARCHITECTURE.md`: source-of-truth boundaries and Rust migration status
- `docs/llama-swap-runbook.md`: install, start/stop, maintenance mode, client pause/recovery, curl, add-a-model
- `docs/model-onboarding-playbook.md`: end-to-end checklist for adding new model families
- `docs/strata-lean.md`: Strata Lean fork architecture, benchmarks, and quality-speed trade-offs
- `docs/inkling-2-mini-optimization.md`: Inkling 2 Mini PolyStrata sweeps and 5-engine shootout
- `docs/stack-audit-and-redesign-2026-11-26.md`: Two-tier residency architecture, hardware diagnostics, and redesign plan
- `maintenance/host-tuning-check.sh`: Read-only CachyOS, DDR5, CPU governor, THP, and VRAM audit script

## Serving

Models are served by [llama-swap](https://github.com/mostlygeek/llama-swap) on
a single OpenAI-compatible endpoint (`http://<host>:8080`). The daemon
hot-swaps burst GPU models on demand and exposes every listed entry in
`llama-swap.yaml` under `/v1/models` (short names route via native `aliases:`).
See `docs/llama-swap-runbook.md`.

For a maintenance window, use `bash maintenance/l3ms-ctl.sh maintenance
status|on|off` (try `--dry-run` first). The controller stops and masks only the
router; it does not pause clients or replay failed jobs. The runbook records
the Lytte, Hermes, Pi, dashboard, and TUI pause/recovery contract.

The same endpoint serves the co-resident E-core utilities pinned to CPU E-cores
(`12-15`) in the non-exclusive `co-resident` group: `embeddinggemma-2`
embeddings (`Q8_0`, 768 dimensions), `liquid-d1-2b` CPU triage and `kokoro-82m`
instant TTS. They run without evicting the active VRAM model and auto-unload
when idle (5 minutes for embeddings, 30 for triage/TTS).

## Downloader CLI (direct)

Run with config file (downloads all enabled models):

```bash
./model_downloader/download_hf_model.py --config model_downloader/models_config.json
```

Pull updates for already-downloaded models (skips models with no local files):

```bash
./model_downloader/download_hf_model.py --config model_downloader/models_config.json --update
```

Single model with pattern filter:

```bash
./model_downloader/download_hf_model.py --repo-id Qwen/Qwen3-32B-GGUF --allow-patterns "*Q6_K*"
```

Throttle concurrency (useful on metered connections):

```bash
./model_downloader/download_hf_model.py --config model_downloader/models_config.json --slow
./model_downloader/download_hf_model.py --config model_downloader/models_config.json --max-workers 2
```

| Flag | Short | Description |
|------|-------|-------------|
| `--config` | `-c` | Path to JSON config file |
| `--repo-id` | `-r` | Single repo to download |
| `--allow-patterns` | `-a` | File glob patterns to include |
| `--ignore-patterns` | `-i` | File glob patterns to exclude |
| `--local-dir` | `-d` | Override local destination directory |
| `--revision` | | Specific branch/tag/commit to pin |
| `--update` | `-u` | Sync updates for models already on disk (skips new ones) |
| `--force-download` | | Re-download all files even if already present |
| `--slow` | | Throttle to `max_workers=4` |
| `--max-workers` | | Explicit worker count |
| `--base-models-dir` | | Override base directory for auto-organized downloads |

When the Rust TUI starts the downloader, it constructs argv directly without a
shell and selects the interpreter in this order:

1. Non-empty `L3MS_DOWNLOADER_PYTHON`.
2. The repository virtual environment (`.venv/bin/python3`, or
   `.venv/Scripts/python.exe` on Windows) when that path is a file.
3. `python3` from `PATH`.

The interpreter is followed by
`model_downloader/download_hf_model.py` and its arguments.
`L3MS_DOWNLOADER_PYTHON` must therefore be one executable path or command name;
it is not parsed as a shell fragment and cannot contain additional flags.

For direct CLI use, the script's portable `#!/usr/bin/env python3` shebang uses
the first `python3` on `PATH`. Activate the intended virtual environment first,
or invoke its Python executable explicitly.

## Dashboard Development

The served-profile data and commands in `docs/generated-models.js` are
generated from `llama-swap.yaml`. Presentation-only values such as measured
throughput and benchmark comparisons live in `docs/dashboard-meta.json`. Every
published local profile receives the same evidence fields; missing historical
values are rendered as `not recorded` rather than inferred from another run.

Reviewed external results live in `docs/community-runs.json` and follow
`docs/community-runs.schema.json`. They render in a separate unranked view and
are never merged into the local RTX 4070 profile array. See
`docs/community-runs.md` for the submission format.

Regenerate after changing either source:

```bash
python3 docs/generate_dashboard_data.py
python3 -m unittest docs/test_generate_dashboard_data.py
```

The public dashboard follows the system colour scheme. Serve `docs/visual/`
alongside `index.html` and `generated-models.js` for the local fonts, provider
marks and GPU illustration shared with the carteakey.dev model cards.

Set `modelCard` to `true` on a `mainModels` entry only after its exact profile
has a card at `https://carteakey.dev/models/#<modelId>`. The gallery keeps that
anchor on the latest edition.

After promoting a faster profile and reviewing its quality gate, record
`cardQualification` on the corresponding `models` entry in `docs/dashboard-meta.json`.
Include `passed` (true), `date` (YYYY-MM-DD), the tested `profileSignature` and
numeric `tps`, and `report` (the qualification report under
`logs/results/<run>/README.md`). Update `updated` and `benchmark`, then regenerate
the dashboard. The site checks the public data daily and prepares a draft card
for review. Omit the attestation for unqualified changes.

Preview locally on a separate port from the router:

```bash
python3 -m http.server 8097 --bind 127.0.0.1 -d docs
```

Do not edit `docs/generated-models.js` by hand.

## Versioning

This project uses semantic versioning. See [CHANGELOG.md](CHANGELOG.md).

## Roadmap Note

The Rust port is active, tracked on the open issues of `carteakey/l3ms`
(mirrored in [TODO.md](TODO.md)). Python remains as the deliberate
Hugging Face downloader compatibility boundary, while the Textual TUI remains
available as a fallback until live Rust Chat smoke verification and release
closure are complete.
