> Sanitized archive of `.local/nemochonk-recovery/vision-128k-20261221/THEORY.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Vision 128K qualification ceiling

This is a stability qualification, not a speed-optimization claim. There is no target to beat the main text profile's tok/s; the ceiling is a safe, correct 131,072-token vision serving point on a 12 GB GPU and 64 GB host.

## Reference measurements

- Main text 128K already allocates successfully at 11,377 MiB peak VRAM in the isolated near-128K run and 11,389 MiB in the live cached run, leaving only about 537 MiB free.
- `--no-mmproj-offload` keeps the 3.14 GiB BF16 vision encoder on the host, so it must not consume expert VRAM. Image tokens and encoder activations still need a temporary buffer; actual peak VRAM must be measured with an image request.
- The same encoder adds host RAM pressure. The launcher therefore raises the reserve from 6,144 to 9,444 MiB. A forced 24-layer pin is only a candidate, not an assumption; lower caps are allowed if the measured minimum MemAvailable approaches 6,144 MiB.
- Decode remains memory-bandwidth bound and prefill compute/transfer bound. No new kernel or quantization is being introduced, so prior main-text tok/s is a reference point, not a guaranteed vision ceiling.

## Pass ceiling

A promotable result must simultaneously have: real 131,072 context allocation, correct image text/color understanding, exact long-context needle retrieval, peak VRAM below 12 GB, minimum MemAvailable at least 6,144 MiB, no isolated-scope swap, and no greedy-argmax flags. Speed alone cannot promote a configuration that misses any of these.
