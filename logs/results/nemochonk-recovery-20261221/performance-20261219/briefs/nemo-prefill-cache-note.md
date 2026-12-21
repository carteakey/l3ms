> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/briefs/nemo-prefill-cache-note.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

Additional harness requirement for the v2 bracket design:

`nc_http_server.hpp` always calls `reuse_prefix`; `timings.prompt_n` is `delta_n`, while `usage.prompt_tokens` is total prompt tokens and `usage.prompt_tokens_details.cached_tokens` is `cache_n`. Repeated identical prompts can therefore report warm/cache-hit prefill rather than the intended full prefill.

Require every measured pass to use a unique prompt variant and verify `cache_n == 0`, `timings.prompt_n == usage.prompt_tokens == exact target`, and `timings.prompt_ms > 0`. Compute prefill t/s from those exact uncached tokens and `prompt_ms`. Record all three values per pass. Do not use repeated identical prompts for measured passes.
