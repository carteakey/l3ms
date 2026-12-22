# MegaChonk v2.1 — P0: Dedicated NemoChonk Chat/Tool/JSON-Schema Parser + Fixed Jinja Template

## Context & References
1. Read `docs/nemochonk/mistral-vllm-fork-audit-20261221.md` §5 (all 7 parser/template bugs vs `mistral/Mistral5-NemoChonk-Preview`).
2. ALSO inspect **Unsloth's fixed NemoChonk chat template** (search HuggingFace / web for `unsloth` NemoChonk / Mistral5-NemoChonk-Preview GGUF `chat_template` / `tokenizer_config.json`, or inspect if any local Unsloth template exists under `~/models` or `/mnt/dev/models` or `/mnt/media/models`). Cross-check every fix Unsloth shipped against `vendor/llama.cpp-chonk/models/templates/mistralai-NemoChonk.jinja` and `mistral-vllm` (`vllm/parser/mistral.py`, `vllm/tokenizers/mistral.py` in `.local/nemochonk-recovery/mistral-vllm/`).

## Isolated Workspace Rules (STRICT)
- Clone `vendor/llama.cpp-chonk` (`HEAD = b6a31fc`) with `git clone --shared vendor/llama.cpp-chonk .local/nemochonk-recovery/v21-20261221/p0-parser/src` and checkout branch `v21/p0-nemochonk-parser`.
- Do NOT edit `vendor/llama.cpp-chonk`, do NOT run GPU jobs, do NOT touch `llama-swap.service`, do NOT commit to `/home/kchauhan/repos/l3ms`.
- You MAY do a fast **CPU-only** build (`-DGGML_CUDA=OFF -DLLAMA_BUILD_TESTS=ON`) in `.local/nemochonk-recovery/v21-20261221/p0-parser/build-cpu` targeting `test-chat` and `test-chat-parser` (or whatever chat test binaries exist in `tests/CMakeLists.txt`) to prove 100% pass!

## Scope of Implementation
Fix all 7 items from §5.2 plus any additional real bug found in Unsloth's NemoChonk template:
1. Dedicated `common/parsers/nemochonk.cpp` (registered/detected on `[MODEL_SETTINGS]` before `ministral_3` at `common/chat.cpp:1470`):
   - Inject `inputs.json_schema` into template `extra_context` so `[MODEL_SETTINGS]{"json_schema": ...}[/MODEL_SETTINGS]` actually works!
   - Emit raw schema-constrained JSON (remove Ministral-3's bogus ```` ```json ... ``` ```` markdown wrapper).
2. Support simultaneous `tools` + `response_format` (`json_schema`) instead of returning early before `has_tools`.
3. Fix `tool_choice="none"`: omit `[AVAILABLE_TOOLS]` (or pass empty tools) and/or forbid `[TOOL_CALLS]` in grammar so raw `[TOOL_CALLS]` never leaks into `content`.
4. Fix `models/templates/mistralai-NemoChonk.jinja` `reasoning_effort` mapping (`xhigh -> max`, `medium -> high`, `minimal -> low`, `none` / `enable_thinking=false` cleanly handled without throwing template exceptions) AND incorporate any verified Unsloth template fixes (documenting exact source & diff).
5. Fix `has_continuation()` empty `[THINK][/THINK]` injection; absorb duplicate `[THINK]` inside reasoning, stray `[/THINK]` in content, and whitespace-only content before `[TOOL_CALLS]`.
6. Support optional `[ARGS]` fallback before `{` in unconstrained parse mode, tolerate trailing text after complete JSON args, and verify `TOKEN` vs `WORD` grammar trigger on `[TOOL_CALLS]`.
7. Fix system-message `reasoning_content` rewrite bug (only rewrite for `role == "assistant"`) and `[MODEL_SETTINGS]` fallback when no user turn precedes generation.
8. Add thorough unit tests covering EVERY ONE of the 7+ cases (and verify existing `test-chat*` tests remain 100% green!).

## Deliverables (under `.local/nemochonk-recovery/v21-20261221/p0-parser/`)
- `0001-p0-nemochonk-parser.patch` (clean `git format-patch` against `b6a31fc` that applies cleanly with `git am` on `vendor/llama.cpp-chonk`).
- `STATUS.md`: exact summary of all fixes (including what Unsloth's template had vs Mistral vLLM vs `llama.cpp`), unit test command & pass output, and any caveats.
- Report completion via `orcherd done`.
