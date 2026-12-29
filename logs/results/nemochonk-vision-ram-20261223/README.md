# NemoChonk vision on host RAM (`--no-mmproj-offload`) — 2026-12-23

**Read with the corrections at the end of this page (added after review, 2026-12-23).**

Switch: `nemochonk-95b-a7b-vision` moved from `--mmproj-on-demand` + `-fitt 768` to
`--no-mmproj-offload` + `-fitt 512` (matching the text profile), deployed through a llama-swap restart at
~18:36 EST. Repo `llama-swap.yaml`, `docs/dashboard-meta.json` and `docs/generated-models.js` reconciled;
`maintenance/check-serving-configs.py --local-paths` passes.

Why: live OOM at 18:23:12 (task 3147, client pi/1.11.0). A 72,628-token prompt with three images failed on the
third mtmd encode: `cudaMalloc failed: out of memory` allocating 647.43 MiB for the encode compute graph with
~594 MiB free VRAM, surfaced to the client as `failed to process mtmd chunk`. First occurrence since Dec 1.
The Dec 21/22 qualification only ever tested one image per request. In host-RAM mode the encode runs on the CPU
and holds no GPU VRAM, so this failure class cannot recur.

Load (18:37:40): MemAvailable 56,428 MiB, `--load-mode auto`, reserve 9,444 MiB, `--moe-cache-mib 3815` at the
512 margin (about 1,181 expert slots, same as the text profile), mmproj worst-case 3,219 MiB on host.

Smoke through the router (`smoke-vision-ram.py`, known-answer `zebra-red.png` from
`logs/results/nemochonk-vision-128k-20261221/`): exact `TEXT: ZEBRA-7241` / `COLOR: red`, finish_reason stop,
10.7 s wall, decode 42.2 t/s, VRAM 11,428 to 11,476 MiB (+48 MiB across the whole request — no encode
transient, against the 647 MiB alloc that failed before).

Live multi-image re-qual (18:45-18:49, task 315, client pi/1.11.0): the user resumed the chat that OOMed at
18:23. The same ~72.6K-token prompt re-encoded all three original image chunks (idx 66572, 67515, 68559 — the
third is the one that failed before) plus a fourth (idx 70295), each on CPU in 32-66 s, then completed:
HTTP 200, 392,384-byte response in 5m16.9s, prompt eval 72,630 tokens in 281 s (258 t/s including the CPU
encodes), 1,466 tokens generated at 42 t/s, `truncated = 0`, no errors, VRAM flat at 11,434 MiB throughout.
Journal excerpt: `live-resume-journal.txt`. This closes the original failure shape live; it also measures CPU
encode time on this engine at roughly 32-66 s per image (the old ~50 s/image figure predates v2.1.0).

Speed row (live router, 2026-12-23 19:00-19:03, GPU slot `nemochonk-vision-ram-bench`, governor performance,
min_perf_pct 17 — comparable to other runs in this state per `cpu-power-state.sh`):

| Arm | Result |
|---|---|
| pp4096 (4,028-token prompt, warmup + 3 probes) | 985.3 t/s median (978.3 / 989.2 / 985.3) |
| pp16k (16,168-token prompt, warmup + 2 probes) | 1,016.09 t/s median (1,016.4 / 1,015.8) |
| decode (768-token generations, warmup + 2 probes) | 44.64 t/s median (44.37 / 44.91) |
| image (zebra-red.png, CPU encode) | encode ~5 s (journal 19:02:19.98 to 19:02:24.81), request wall 7.9-10.2 s, exact `TEXT: ZEBRA-7241` / `COLOR: red`, VRAM delta 0 MiB |

VRAM moved 11,390 to 11,568 MiB across the whole bench (+178 MiB, no encode transient). Environment capture:
`speed-row-frontmatter.yml`, `speed-row-warn.txt`, `speed-row-cpu.txt`. Full probe output: `speed-row.json`,
`image-arm.json`, `speed-row-journal.txt`. Dashboard `tps`/`pp` updated to 44.6 / 985.3 (were 39.6 / 671.8 from
the on-demand v2.0 shootout). No A/B against on-demand was run; those figures remain in
`logs/results/megachonk-v20-20261221/`.

Files: `smoke-vision-ram.py` (probe), `smoke-result.json`, `live-resume-journal.txt`, `speed-row.json`,
`image-arm.json`, `speed-row-journal.txt`, `speed-row-frontmatter.yml`, `speed-row-warn.txt`, `speed-row-cpu.txt`.

## Corrections (2026-12-23, after review)

The text above is unchanged. The raw files in this directory support these readings instead:

- **Five images, not four.** `live-resume-journal.txt` also shows an encode at idx 71339. From "encoding mtmd
  batch" to "decoding image batch":

  | idx | Image tokens | CPU encode |
  |---:|---:|---:|
  | 66572 | 942 | 36.4 s |
  | 67515 | 1,043 | 32.0 s |
  | 68559 | 1,735 | 65.8 s |
  | 70295 | 1,043 | 32.0 s |
  | 71339 | 1,287 | 43.2 s |

  Together about 209 s of the 281 s prompt time.
- **Encode time probably follows image size, not load.** The ~5 s figure is for a 199-token image. The 32-66 s
  images were 942 to 1,735 tokens. No run varied load with the image held fixed, so "32-66 s under load"
  (used in the model page, changelog and dashboard until this correction) was not supported.
- **Decode probes were short.** `speed-row.json` records replies of 171 and 131 tokens, not 768. The 44.64 t/s
  median stands for replies of that length; the live chat wrote 1,466 tokens at 42.03 t/s.
- **The first image probe did not pass.** `speed-row.json` has `answer_ok: false`: the reply stopped at 64 tokens
  with only `TEXT:`. The rerun in `image-arm.json` gave the exact answer (10.2 s).
- **"No encode transient" was not measured in the probes.** They read VRAM only before and after each request.
  The encoder being on the CPU (`--no-mmproj-offload`) is the reason to expect none.
