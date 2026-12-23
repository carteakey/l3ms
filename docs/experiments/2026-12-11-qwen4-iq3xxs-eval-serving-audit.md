> Preserved from the local Orcherd working area on 2026-12-21. This is a historical point-in-time audit at HEAD `3ce0fe4`; its line numbers and line counts are historical. Host paths are redacted.

## Current revalidation (2026-12-21)

- **H1 remains:** `src/llama_swap.rs:71` still sets `LOAD_TIMEOUT` to 60 seconds while `llama-swap.yaml:15` allows a 500-second health check.
- **M1 remains:** the local-path flag tuple in `maintenance/check-serving-configs.py` still omits `--ple`.
- **M2 remains:** the Param Builder actions are still no-ops in `src/app.rs`, and `src/param_builder.rs` still emits `--port ${PORT}` unconditionally.
- **M3 remains:** `maintenance/check-serving-configs.py:195` still uses the broad `"strata" in raw_cmd` substring test.
- **L1 is fixed:** `maintenance/check-serving-configs.py:388-392` now validates startup preload IDs.
- The other historical findings were not fully revalidated in this pass. Treat the original report as evidence and the list above as the current confirmed subset.

---

# T4 Result: Long-Context Cross-File Serving/Rust Audit

**Mode:** read-only audit. No tracked repository files were edited; no branch or commit
(working tree unchanged except this report under `.local/`, HEAD `3ce0fe4`).
All seven scoped files were read in full, plus cross-referenced `src/app.rs`,
`src/serve_config.rs`, `src/commands.rs`, `l3ms/config_store.py`, `schemas/serve/*.json`,
the nine vendor Strata JSON configs, and the live llama-swap router on this host.

**Baseline (all passing):**
- `python3 maintenance/check-serving-configs.py --local-paths` → `Serving config check passed`, exit 0.
- `python3 maintenance/gen-serve-schema.py --check` → all 10 builds `ok`, exit 0.
- Live `GET /running` (authenticated, key never echoed) returns `{"running":[{"model":…,"state":"ready",…}]}`, matching `parse_ready_model_ids` in `src/llama_swap.rs`.
- All `param_registry.rs` aliases (`-fitt`, `-fitc`, `-Cr`, `-tb`, `-np`, `-lm`, `-nkvo`, `-cmoe`, `-ncmoe`, `-sm`, `-ts`, `-mg`, `-dev`, …) exist in the current `vendor/llama.cpp` build's `--help`; every registry long flag is present too.
- `_build_name` (check-serving-configs.py) and `build_name` (gen-serve-schema.py) agree, and every vendor Strata config `exe` maps to an existing `schemas/serve/<build>.json` (e.g. `vendor/strata-q4-next/components/shapes/q4_lite/engine/.../strata` → `strata-q4-next-strata.json`).

---

## High

### H1 — `LOAD_TIMEOUT = 60 s` under-times every cold load the router can legally hold; TUI reports false failure
- `src/llama_swap.rs:71` — `const LOAD_TIMEOUT: Duration = Duration::from_secs(60);`
- `src/llama_swap.rs:265` — `load_model()` GETs `/upstream/<id>/health` with that 60 s timeout; `src/llama_swap.rs:214` — `activate_model_once()` caps at `timeout.min(LOAD_TIMEOUT)`.
- `src/app.rs:3403` — the TUI's generic "Loading <model>" action calls `client.load_model(&model_id)` for **any** model id, including `comfyui_auto` and cold LLMs.
- `llama-swap.yaml:15` — `healthCheckTimeout: 500`. Upstream schema (docs/config-schema.json): "Number of **seconds** to wait for a model to be ready… the countdown restarts each time the progress value changes." So the router holds the health request for up to 500 s.
- `AGENTS.md` Media lane: "Budget **~246 s** for ComfyUI cold start."

**Failure mode:** the router holds `/upstream/comfyui_auto/health` until ComfyUI is healthy (~246 s documented), while the Rust client aborts at 60 s and the job history records `failed to GET …`. The model still loads in the background, so the TUI shows a failed load for a load that succeeds. Any cold load over 60 s (all media engines, and Strata cold captures on a busy VRAM) hits this deterministically.

**Fix:** raise `LOAD_TIMEOUT` to at least the router's hold budget for the targeted id (e.g. 300 s for media ids, or a per-id budget), or treat a client timeout as "acknowledged, readiness unconfirmed" and follow up with `ready_model_ids()` polling instead of an error.

---

## Medium

### M1 — `check-serving-configs.py --local-paths` never verifies `--ple` paths (the PLE-on-NVMe rule is unguarded)
- `maintenance/check-serving-configs.py:189` — the path-existence loop only covers `("-m", "--model", "--mmproj", "--spec-draft-model")`.
- `llama-swap.yaml` uses `--ple <DEV_ROOT>/models/PLE-Q8/…-00002-of-00002.gguf` in three entries (`qwen38-flash-next`, `qwen38-flash-next-exp`, `qwen38-flash-next-vision`). AGENTS.md makes the PLE table location a hard rule ("PLE SSD rule").

**Reproduction (sandboxed copies under /tmp, repo untouched; since removed):**
```
# A: copy of llama-swap.yaml with the --ple path replaced by a nonexistent file
python3 maintenance/check-serving-configs.py --root /tmp/<WORK_DIR> --local-paths
→ "Serving config check passed (with local path verification)."   # exit 0 — GAP
# B: control, identical copy with a -m path broken
→ "ERROR: llama-swap.yaml [qwen4-35b-a3b-llama]: missing -m path …BROKEN-M-CONTROL.gguf"  # exit 1
```
**Fix:** add `"--ple"` (and `--spec-draft-model` is already there; consider `--lora`/`--draft` if used later) to the flag tuple at line 189.

### M2 — The entire Param Builder is inert: every command is a no-op, and its save path would emit the wrong port macro if wired
- `src/app.rs:2989-2997` — all nine variants (`OpenParamBuilder`, `ParamBuilderToggleFocus`, … `ParamBuilderSaveToYaml`, `ParamBuilderImportEntry`, `ParamBuilderOpenPresets`, `ParamBuilderClearAll`) fall into `=> {}`.
- `grep -rn "param_builder::" src/ --include=*.rs` finds callers only inside `src/param_builder.rs` itself: `replace_entry_cmd` and `cmd_body` have **zero** call sites in the app, despite the module doc (`src/param_builder.rs:7`) saying "snapshot + SIGHUP are handled by the caller". `src/serve_editor.rs`/`src/serve_config.rs` implement the live editor path instead and do run `check-serving-configs.py --local-paths` (`src/serve_editor.rs:486`).
- Latent second bug in the same module: `src/param_builder.rs:583` unconditionally appends `--port ${PORT}`, while `import()` strips the original `--port` token entirely. 21 yaml lines bind `--port ${inference_port}` (grep count), and `check-serving-configs.py:158-171` enforces that any entry whose proxy is `http://127.0.0.1:${inference_port}` must contain `--port ${inference_port}`. If the builder were wired to save, saving any fixed-port entry would produce `proxy → :8089` with the server on an auto-incremented `${PORT}` (10001+), i.e. an unreachable model — caught only by the checker, not by the builder.

**Fix:** either delete the dead module and its commands, or wire it through the same snapshot+check+SIGHUP flow `serve_editor.rs` uses, and make `cmd_body()` preserve the entry's original port macro (import it instead of dropping it).

### M3 — `is_strata` is a whole-cmd substring test; one stray "strata" misclassifies a llama.cpp entry and fires the Strata-only `allowed_hosts` gate
- `maintenance/check-serving-configs.py:181` — `is_strata = "--engine strata" in raw_cmd or "strata" in raw_cmd`.

**Reproduction (synthetic sandbox root, since removed):** a llama.cpp entry whose cmd contains `--alias strata-flavored --config cfg.json` produced
`ERROR: …/cfg.json: missing '<HOST_TS_NET>' in allowed_hosts (breaks Tailscale DNS rebinding check)`;
the identical entry renamed `plain-flavored` produced no such error. The allowed_hosts gate (line ~219) is meant for Strata/PolyStrata JSON only.

**Fix:** drop the `"strata" in raw_cmd` disjunct and keep only `"--engine strata" in raw_cmd` (every Strata entry in the yaml passes `--engine strata`), or detect via the expanded binary path containing `serve/server.py`.

---

## Low

### L1 — `hooks.on_startup.preload` ids are never validated
`maintenance/check-serving-configs.py` validates `groups.*.members` against model ids and aliases (lines ~199-213) but never checks `hooks.on_startup.preload`. Reproduced: with `preload: ["preload-typo-does-not-exist"]` in a sandboxed copy, the checker still prints "Serving config check passed", exit 0. A typo'd preload only surfaces at llama-swap startup. Fix: validate preload ids against parsed model ids the same way group members are.

### L2 — Dead macros and a stale "experimental" tier (config drift)
- `llama-swap.yaml:34` `qwen38_mtp_server`, `:35` `qwen38_exp_server`, `:60` `inkling2_server` have **zero** `${…}` references in any cmd (grep count 0 each).
- The entry named/described as the experimental MoE-cache tier, `qwen38-flash-next-exp` (`llama-swap.yaml:373`), actually serves from `${qwen38_master_server}` (`:380`) — not `${qwen38_exp_server}` as the macro comment (`:32`, "exp (#30966 MoE LRU cache)") implies. `schemas/serve/llama.cpp-master.json` shows master already parses `--moe-cache-mib`/`--moe-cache-cpu-share`, so the "experimental" tier is functionally the same binary as gold; the name/description are stale. Fix: point the entry at `${qwen38_exp_server}` (or rename it), and delete or annotate the unused macros.

### L3 — `$schema` URL in `llama-swap.yaml:1` is dead upstream (editor validation broken)
The modeline points at `…/refs/heads/main/config-schema.json`; that URL now returns **404** (verified via fetch). Upstream PR #1418 (mostlygeek/llama-swap, merged 2026-12-07, "docs: make docs/config-schema.json the single schema file") moved it to `docs/config-schema.json`. Fix: update the modeline to the new path.

### L4 — Rust `config_store.rs` parity with the Python store diverges on two inputs (docstring claims identical schema)
`src/config_store.rs` documents "Normalize arbitrary JSON using the same schema and defaults as the Python implementation" (vs `l3ms/config_store.py`). Demonstrated against the real Python module:
- `max_workers: true` → Python keeps `True` (`l3ms/config_store.py:50-54`, `isinstance(True, int)` passes); Rust drops it to `None` (`src/config_store.rs:107`, `Value::as_u64()` rejects bool). Rust's own `validate_json_config` even accepts `true` with an explicit compat comment (`src/config_store.rs:228-232`), so Rust is internally inconsistent too.
- `allow_patterns: 17` → Python **crashes** (`TypeError: 'int' object is not iterable`, reproduced by running `l3ms/config_store.py::normalize_model`); Rust maps it to `"17"` (its test `normalizes_models_and_discards_unknown_fields` asserts `["*.gguf", "17"]`).
- `python_string` renders lists/objects as JSON (`["a"]`) where Python's `str()` renders `['a']` — serialized configs would differ for malformed inputs.
Fix: pick one behavior (recommend Rust's) and backport it to the Python store, or soften the parity docstring.

### L5 — `parse_cmd_block` rejects folded `cmd: >-` entries while `replace_entry_cmd` accepts them (asymmetric, in the dead module)
`src/param_builder.rs:602` requires `cmd:` followed by `|`, so the five folded-scalar entries (`llama-swap.yaml:134, 504, 517, 535, 545` — kokoro-82m, comfyui_auto, ace-step-1.5, nemotron-3.5-transcribe, and one more) are non-importable, yet `replace_entry_cmd` (line ~615) matches any `cmd:` regardless of scalar style. Moot while M2's dispatch is a no-op; relevant if the builder is ever wired.

---

## Checked and clean (no finding)
- `/running` wire shape vs `src/llama_swap.rs` parser (live probe matches).
- Registry aliases vs current `llama-server --help` (all present).
- Schema build naming consistency `gen-serve-schema.py` ↔ `check-serving-configs.py` ↔ vendor `exe` fields.
- Alias collisions/duplicates in the yaml (none; checker enforces).
- `groups.co-resident` members and the non-exclusive `${PORT}`-only rule (all conform).
- `normalize_base_url`, model-id percent-encoding, and bounded-body handling in `llama_swap.rs` (covered by its own tests; reviewed, sound).
- `config_store.rs` snapshot/restore containment and undo-snapshot ordering (reviewed; sound, well tested).

## Verification commands run
```
python3 maintenance/check-serving-configs.py --local-paths        # pass, exit 0
python3 maintenance/gen-serve-schema.py --check                   # pass, exit 0 (10 builds ok)
grep -c '${qwen38_mtp_server}'; grep -c '${qwen38_exp_server}'; grep -c '${inkling2_server}'   # 0, 0, 0
vendor/llama.cpp/build/bin/llama-server --help | <alias sweep>    # all registry aliases present
sandbox A/B/C/D/E copies under /tmp (removed) for M1/M3/L1 repros
python3 l3ms/config_store.py normalize_model demos for L4
curl (auth header only, key never echoed) GET /running            # shape match
```
Not run: `cargo test` (heavy link per AGENTS memory hygiene; findings cite code + live evidence instead), and no live load/unload of any model (would evict the resident LLM serving this agent).