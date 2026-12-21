> Sanitized archive of `.local/nemochonk-recovery/replay-20261221/chonk-review.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Chonk replay review: src/llama-graph.cpp and src/llama-moe-cache.cpp

Read-only source audit. No builds, no edits, no git changes.

## Method and terms

- CHAMP = `vendor/llama.cpp-chonk` (local champion; `git apply -R --check champion.patch` is clean in this tree, so champion.patch post-image == CHAMP exactly).
- V122 = `.local/nemochonk-recovery/replay-20261221/llama` (reconstructed v1.2.2).
- Reverse check of champion.patch against V122 fails only in these two files (reproduced with `patch -R --dry-run -p1` in V122: graph.cpp hunk 4 FAILED at old-side 2622 = new-side 2625; moe-cache.cpp hunk 1 region at 1087 plus hunk 2 region). Note: `git apply --check` validates only hunk regions, not whole files.
- "Missing local semantics" = in CHAMP but absent from V122 (would be lost rebasing onto v1.2.2). "Upstream supersets" = in V122 beyond CHAMP.
- Line numbers below are CHAMP : V122 unless noted.

## src/llama-graph.cpp

Local semantics present in BOTH (not missing): `after_lookup` parameter on both `build_moe_ffn` overloads (2416, 2465 : 2417, 2466; headers graph.h 1320, 1346 : 1321, 1347); deferred expand + post-lookup callback (2628-2630, 2638-2641 : 2631-2633, 2641-2644). The NemoChonk wiring that produces `after_lookup` (mixer lambda, `can_prefetch` gate) is also in V122 `src/models/nemochonk.cpp:256-266, 323, 336-339`.

Missing local semantics: none semantic. Only a comment differs in `build_lora_mm_id` (fn at 2002): CHAMP 2013 "the experts in the MoE cache are selected by their slots" vs V122 2013-2014 "Only substitute the weight...".

Upstream supersets (V122-only):

1. Prefill weight staging in `build_lora_mm_id`: V122 2014 `ggml_tensor * staged = slots == nullptr && moe_cache ? moe_cache->prefill_weight(*this, w, il) : nullptr;` used at 2016 (`staged ? staged : w`); CHAMP 2015 passes `w` directly. Backed by `prefill_weight` in moe-cache.cpp (V122 3315-3338, decl moe-cache.h:117).
2. `defer_after_lookup` generalization: V122 2628 `const bool defer_after_lookup = bool(after_lookup) && arch != LLM_ARCH_NEMOCHONK;`. For non-NEMOCHONK archs the expand stays early (2631 `if (!after_lookup || defer_after_lookup)`) and the callback is not run after the lookup (2641 `if (after_lookup && !defer_after_lookup)`) but forwarded to `build_experts` (2811). For `LLM_ARCH_NEMOCHONK` defer=false, so behavior is identical to CHAMP.
3. `early` flag threaded into the cache lookup: V122 2637 passes `bool(after_lookup)` as the new 8th aggregate member `llama_moe_cache_layer::early` (moe-cache.h:23, "independent mixer follows the lookup"); CHAMP 2634 passes 7 members (struct at moe-cache.h:14-22). V122 `build_lookup` writes it to the assign node kernel-visible state: moe-cache.cpp:3938 `assign->op_params[GGML_INTERNAL_OP_PARAMS + 5] = layer.early ? 1 : 0;`. CHAMP has no kernel-visible signal; the callback only reorders graph construction.
4. `build_experts` trailing `between_passes` callback: V122 graph.cpp:2811 forwards `defer_after_lookup ? after_lookup : std::function<void()>{}`; decl moe-cache.h:89-91 (comment 88: "runs after the cached-hit pass and before the miss pass"); invoked at moe-cache.cpp:4042-4044 between the two expert passes. CHAMP graph.cpp:2808 and moe-cache.h:86-87 have no such parameter.

Why hunk 4 (`@@ -2622,12 +2625,21 @@`) fails: the post-image expects CHAMP's exact body (2628 `if (!after_lookup)`, 2634 7-member aggregate, 2638 `if (after_lookup)`); V122 has the refined forms at 2628/2631/2637/2641.

## src/llama-moe-cache.cpp

Local semantics present in BOTH (not missing): `enabled()` env helper (CHAMP 1090-1093, added by champion hunk 1 after `scales };` at 1087-1088 : V122 1118-1121); prefetch flag gated on `LLAMA_NEMOCHONK_MOE_PREFETCH` (CHAMP 1095 : V122 1132 fallback inside `prefetch_enabled`, initialized at 1248); `can_prefetch` (CHAMP 2944-2950, decl moe-cache.h:78 : V122 3819-3829, decl moe-cache.h:80).

Missing local semantics (CHAMP-only, absent from V122):

1. Pinned-mmap tolerance in `supports_in_graph`: CHAMP 2132-2134 accepts an expert weight whose buffer type != `buft_host` when `pins.has(w)` (comment: "experts either sit in a pinned host buffer, or in mmap'd memory pinned here at load"). V122 2376-2377 dropped the `&& !pins.has(w)` clause and its comment; it strictly requires the host buffer type. V122 is stricter for registered-mmap experts (pins still exist in V122, used by `begin_prefill` at ~3260).
2. Degraded-borrow fallback in `borrow_create`: CHAMP erases the moved layers from the source group first (2710-2712), commits ownership (push_back, `layers[il].ig = ib`, `reset_layers`, `borrow.ig = ib`, log; 2714-2736), then attempts `init_dev(ib, false)` (2737-2743); on failure it only warns "the moved layers are looked up on the host", clears `groups[ib].dev`, and CONTINUES — the borrow stands with host lookup. V122 2958-2979 instead validates device state BEFORE committing: on `init_dev` failure or `!dev.ok` it warns "skipping MoE cache borrow", restores `borrow.ig = -1`, `n_bytes = 0`, `buf_size`, `groups.pop_back()`, and returns; the source erase happens only after success (2981-2985, same erase operation as CHAMP 2710-2712, reordered). The "borrow survives device-state failure as a host-looked-up borrow" semantics do not exist in V122.

Upstream supersets (V122-only), by region:

1. Hunk-1 site (CHAMP 1095): prefetch flag now initialized via `prefetch_enabled()` (V122 1128-1133, 1248) — new env `LLAMA_CHONK_MOE_PREFETCH` takes precedence; falls back to `LLAMA_NEMOCHONK_MOE_PREFETCH`; plus `enabled_default_true` (1123-1126). Surrounding apparatus added at the same site: `prefill_stats bulk` (1135-1140), stream flags `LLAMA_MOE_PREFILL_STREAM` / `_SELECTIVE` / `_LOOKAHEAD` (default-true) / `_TRACE` (1141-1144), `prefill_hits` (1145), CUDA `prefill_plan` struct with routes/tags/producer/fence state machine (~1147-1245), `json_stats` = `LLAMA_MOE_CACHE_STATS` (1247), `token_input` (1251-1256). This is why reverse hunk 1 fails at 1087: V122 has ~130 lines between `enabled()` (1118) and `const bool prefetch` (1248) where the post-image expects them adjacent before `struct stats`.
2. Stats evolution: `counts[2]` -> `counts[5]` "hits, fills, optional CPU misses, early fills and warm hits" (CHAMP 1065 : V122 1093); clock tensor `n_layer + 2` -> `n_layer + (json_stats ? 5 : 2)` (CHAMP 2065 : V122 2307); `stats_small::add_device` + `MOE_CACHE_STATS` JSON serializer (V122 1263-1314); JSON dump in `download` when `json_stats` (V122 3133-3136); read size gated on `json_stats` (V122 2457).
3. In-graph lookup width: CHAMP hard-codes `static constexpr int64_t max_in_graph = 8;` (1107) used at 2059, 2092, 2288. V122 adds per-device verified `dev.max_in_graph` (1090, set at 2325) from a `supports_in_graph` binary search (2383-2393), env cap `LLAMA_MOE_CACHE_MAX_IN_GRAPH` via `configured_max_in_graph()` (1321-1337, default `max_batch`), cap logic at 2294-2301, gate at 2534 (`n_tokens <= grp.dev.max_in_graph`), `n_max` at 2336. `supports_in_graph` changed bool -> int64_t max-tokens (CHAMP 2100-2143 : V122 2344-2395, n_tensors 5 -> 18).
4. LRU `invalidate_range(first, limit)` (V122 123-144) detaching overwritten slots from their classes; used by `end_prefill` at 3780.
5. Prefill streaming pipeline (CUDA-only, MXFP4 expert pairs), V122 3205-3817, decls moe-cache.h:116-121, hooked from `llama-context.cpp:2142, 2147` (outside these two files):
   - `begin_prefill` (3215-3313): gates on `stream_prefill`, min tokens (default 128, env `LLAMA_MOE_PREFILL_STREAM_MIN_TOKENS`), single CUDA device, `cpu_share == 0`, no reader, contiguous MXFP4 expert pairs, >= 2 routes, 2 banks, pool head >= 1 GiB (`prefill_head` 3206-3209).
   - `prefill_weight` (3315-3338): substitutes bank views for host weights during prefill (consumer: graph.cpp:2014).
   - `prepare_prefill` (3340-3387): verifies fence nodes in topological order, installs `ggml_backend_sched_set_prefill`.
   - `prestage_layer` (3389-3597): speculative top-K prestage ranked by CRF + `prefill_hits` history (env override `LLAMA_MOE_PREFILL_LOOKAHEAD_K`), async producer when bounce buffers are needed.
   - `stage_layer` (3599-3813): selective router-ids readback (`ggml_cuda_prefill_read_ids`), prestaged-hit reuse, H2D/D2D copies with guard zeroing, `PREFILL_TRACE` output.
   - `end_prefill` (~3770-3817): drain, `invalidate_range` on touched lease slots (3780), slot-map corruption sweep, view detach, plan reset.
   - Supporting includes: `ggml-cuda.h` + `<future>` under `GGML_USE_CUDA` (11-14), `<locale>` (27); `cuda_prefill` teardown (1947-1952).
6. `can_prefetch` refined (CHAMP 2944-2950 : V122 3819-3829): V122 drops the upfront `!pimpl->prefetch` check, adds a CUDA selective-plan shortcut (`if (pimpl->plan && pimpl->plan->selective) return ig >= 0;`, 3822-3827), final gate `return pimpl->prefetch && ig >= 0 && pimpl->lookup_in_graph(g, ig);` (3828). CHAMP's logic equals V122's non-plan path. This body difference (plus the 614-line apparatus inserted before it) is why reverse hunk 2 (`@@ -2934,6 +2941,14 @@`) fails.
7. `build_lookup` additions: selective-plan route registration recording `selected_experts` + router end node with a node tag (V122 3866-3888); `count_tokens` JSON-stats input counting (3915-3922, called at 3937 and 3989); the `early` -> `op_params[5]` write (3938, see graph.cpp item 3).
8. `build_experts` `between_passes` parameter (signature 4015-4016, invocation 4042-4044; see graph.cpp item 4).

Not a loss: the CHAMP 1637-1671 block (device `init_dev` loop, `GGML_BACKEND_BUFFER_USAGE_WEIGHTS` setup, per-device cache-size logging) appears verbatim in V122 at 1785-1830 — diff hunk `1637,1671d1900` is a relocation inside the same init function, not missing semantics.

## Summary

- graph.cpp: CHAMP semantics fully contained in V122; V122 adds 4 supersets (prefill_weight staging, defer_after_lookup for non-NEMOCHONK archs, `early` flag into `build_lookup`/`op_params[5]`, `between_passes` in `build_experts`). No local semantics would be lost.
- moe-cache.cpp: 2 genuine CHAMP-only semantics absent from V122 (pinned-mmap tolerance in `supports_in_graph` 2132-2134; degraded-borrow host fallback in `borrow_create` 2737-2743). Everything else local (`enabled()`, `LLAMA_NEMOCHONK_MOE_PREFETCH`, `can_prefetch`) survives in V122, generalized. V122 adds a large prefill-streaming pipeline plus stats/width/LRU supersets listed above.
