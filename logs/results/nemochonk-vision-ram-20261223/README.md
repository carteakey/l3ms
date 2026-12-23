# NemoChonk vision on host RAM (`--no-mmproj-offload`) — 2026-12-23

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

Open:
- Multi-image long-context re-qual (the original 72K three-image shape).
- Speed re-bench in this mode; `docs/dashboard-meta.json` tps/pp still carry on-demand figures.
- CPU encode time per image on this engine: the old ~50 s/image figure predates v2.1.0; this smoke finished
  image plus answer in 10.7 s wall.

Files: `smoke-vision-ram.py` (probe), `smoke-result.json` (observed output).
