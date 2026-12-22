# P0: NemoChonk parser and template (v2.1)

Commit `e9ecaac` on `v21/p0-nemochonk-parser` (base b6a31fc). Patch: `0001-p0-nemochonk-parser.patch`
(`git apply --check` and `git am` on a clean b6a31fc clone give the same tree).

## Enabling it
- `LLAMA_NEMOCHONK_PARSER=1` in the llama-server environment (read when templates load). Default off = Ministral 3 handler.
- `--chat-template-file .../models/templates/mistralai-NemoChonk.jinja` is REQUIRED. The GGUF's embedded template
  (787 chars) is text only: no tools, no schema, no reasoning history, unknown effort silently becomes `low`.
  Both llama-swap NemoChonk entries already pass the flag, pointing into vendor/llama.cpp-chonk.
- The template edits are NOT gated: applying the patch in vendor changes them at the next model load, even before a rebuild.
- With the embedded template and the gate on, reasoning/effort/schema grammar work; tools are not rendered (warning logged).

## What changed
1. json_schema goes into [MODEL_SETTINGS]; bare JSON answer.
2. tools + json_schema in one request. Also needed a server change: server-common.cpp rejected the combination for
   every model (the audit missed this). Other templates still get that error.
3. tool_choice "none": tools stay in the prompt (mistral_common renders them), grammar forbids [TOOL_CALLS],
   parser discards a call if parsed without grammar.
4. Effort aliases, "none" / enable_thinking=false (effort low + closed [THINK][/THINK]).
5. No empty [THINK][/THINK] on continuation; duplicate [THINK], stray [/THINK], whitespace before tool calls.
6. [ARGS] optional and trailing text dropped in the parser only; the grammar still requires [ARGS], no trailing text.
7. No system reasoning_content rewrite at all; settings emitted without a user turn only if effort/schema is explicit.
Extra: with a schema or tool_choice none, the grammar requires [/THINK]. GBNF drops the lookahead, so
`[THINK]text{json}` was a valid sentence. The Ministral 3 handler has the same pattern (left unchanged).

## Our own choices (NOT mistral_common behaviour)
mistral_common 1.13.1 + the model's tekken.json (HF mistralai/NemoChonk-Nano-95B-A7B-Preview @ 001e8a39) accepts only
low/high/max and REJECTS none, minimal, medium, xhigh.
- minimal->low, medium->high, xhigh->max (the audit's proposal)
- none / enable_thinking=false: low + prefilled [THINK][/THINK]
- [MODEL_SETTINGS] without a user turn: mistral_common emits none; we emit only for explicit effort/schema.

## Unsloth
`unsloth-pr755.diff` is real and about NemoChonk: unslothai/llama.cpp PR #755, head 963fc607, merged 2026-12-19,
identical to `gh pr diff`. A public template is embedded in unsloth/NemoChonk-Nano-95B-A7B-Preview-GGUF @ 230bd636
(an earlier form of the PR's template; its effort handling still rejects medium/xhigh/none).
Adopted (re-written, not copied): schema in settings, bare JSON, no empty think block, `reasoning` alias,
trailing-space strip for plain assistant turns (string content only; matched against mistral_common output).
NOT adopted, still open:
- literal `[INST]` etc. typed by a user is tokenized as a control token (their per-part tokenization). Injection risk.
- assistant `{"type":"thinking"}` content parts are rejected
- `"arguments": ""` in history fails to parse
- image-first ordering / typed media parts (vision)
- json_object: server sends {"type":"object"}; mistral_common uses anyOf object|array
- continuing a non-JSON prefill with an object/array schema

## Audit corrections
- #6 TOKEN trigger: not a bug. common_sampling_add_grammar_triggers converts a single-token preserved WORD to TOKEN
  (common/sampling.cpp ~1145-1163; by reading, not run with the real vocab).
- #4 mapping is not upstream behaviour (above). #7a fallback contradicts mistral_common.

## Tests (CPU, Release, GGML_CUDA=OFF)
Build: `./base.sh <tree> <prefix>` = `../heavy.sh cmake --build build-cpu --target test-chat test-chat-peg-parser
test-chat-auto-parser test-chat-template test-jinja test-json-schema-to-grammar -j 2`, then each binary from <tree>.
Configure: `cmake -S src-base -B build-cpu -DGGML_CUDA=OFF -DCMAKE_BUILD_TYPE=Release -DLLAMA_BUILD_TESTS=ON
-DLLAMA_BUILD_UI=OFF -DLLAMA_USE_PREBUILT_UI=OFF -DLLAMA_OPENSSL=OFF`
Baseline b6a31fc: 6/6 pass. Patched: 6/6 pass (auto-parser 531/0, peg-parser 215/0, jinja 1782/0 with 6 skipped;
test-chat "All tests passed"). New: test_nemochonk in tests/test-chat.cpp, all 7 cases; parser cases also stream
prefix by prefix.

## Not run
GPU, model load, llama-server binary/HTTP (server-common.cpp compiled via server-context, the tools+schema request
path itself is untested), real-tokenizer special-token streaming, images, KLD, Windows.

## Risks
- Parsing without grammar of reasoning cut off before [/THINK] behaves like Ministral 3 (not examined).
- tool_choice "none" and tools+schema now sample under an eager grammar: CPU cost and MTP interaction unmeasured.

## Coordinator recipe (GPU)
1. `git am` the patch in vendor/llama.cpp-chonk (or a copy), rebuild llama-server.
2. A = gate off, B = `LLAMA_NEMOCHONK_PARSER=1`, same flags. Requests: response_format json_schema; tools + schema (B only);
   tool_choice none with "call the tool anyway"; reasoning_effort none/medium/xhigh; enable_thinking=false;
   streaming single and parallel tool calls; continue_final_message. Compare `__verbose.prompt` and output.
3. Speed: tg_steady on a plain chat (no grammar, expect no change) and on tool_choice none with MTP on.
4. KLD: no logits/kernel change, teacher-forced KLD on identical token ids should not move; run the standard gate
   once on the promoted build as policy requires.
