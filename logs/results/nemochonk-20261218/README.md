# NemoChonk Nano MXFP4 on a 12 GB RTX 4070

This is a local text-only experiment. [Capacity estimates and shard hashes](THEORY.md) and the [experiment log](PLAN.md) explain the placement. No serving alias or default has changed.

## Results

Keep the existing [AtomicChat MXFP4_MOE](https://huggingface.co/AtomicChat/NemoChonk-Nano-95B-A7B-Preview-GGUF) shards. They preserve the original expert weights. Q4_K_M would requantize the experts and add about 5.7 GB. IQ2_M is a smaller fallback for memory pressure, with unmeasured quality here.

For short chats, start with the **llama.cpp cache** configuration. It keeps the expert backing store mapped from disk and sets `--cpu-moe --moe-cache-mib 5632` on top of the [common flags](probe.py). Both trials beat the CPU controls in median decode. Peak card use left only 553 MiB free. The result depends on how many expert pages remain cached between requests.

| Run | Configuration | Ready in seconds | Prompt tokens/s | Decode tokens/s | Median reply seconds | Read GiB | Peak card MiB | Exact |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| first/0 | CPU experts | 55.10 | 18.39 | 9.91 | 3.75 | 12.56 | 6,255 | 6/6 |
| first/1 | GPU expert cache | 25.64 | 18.71 | 19.36 | 2.66 | 6.70 | 11,729 | 6/6 |
| first/2 | CPU experts | 25.06 | 11.81 | 5.94 | 6.14 | 7.57 | 6,079 | 6/6 |
| second/0 | Strata, experimental | 158.65 | 22.99 | 19.05 | 2.34 | 13.90 | 11,109 | 6/6 |
| second/1 | GPU expert cache | 31.59 | 13.57 | 15.08 | 3.36 | 12.68 | 11,729 | 6/6 |

Rates are medians. Reads sum the six requests after warm-up, excluding model loading. The first CPU run overlapped compilation and the controls varied substantially. Treat these as exploratory results. [First run](first/) and [second run](second/) include the raw ledgers. The aborted first/3 startup has no ledger. Regenerate the comparison with `python3 summarize.py first second` from this directory.

Strata held 1,736 of 14,336 experts in VRAM and hit 60–78% on measured requests. Its 6.6 GB/s startup probe failed the 20 GB/s benchmark gate. A [standalone transfer test](link.csv) reached 25.15 GB/s after sustained copies. This leaves the engine comparison inconclusive. The scratch writes and startup cost make Strata a poor fit for frequent model switches on this host.

## Try the llama.cpp configuration

Use this command from the repository root during an idle, exclusive GPU handoff with the router stopped. Run `tailscale ip -4` before starting. The test server binds only to loopback. Stop it before restoring the router.

```bash
ll=vendor/llama.cpp-master-next
"$ll/build/bin/llama-server" \
  -m /mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf \
  -c 2048 -np 1 -b 128 -ub 128 -t 6 -tb 10 -ngl 99 --fit off \
  --load-mode mmap --cpu-moe --moe-cache-mib 5632 --no-warmup \
  --jinja --chat-template-file "$ll/models/templates/mistralai-NemoChonk.jinja" \
  --reasoning-effort low --host 127.0.0.1 --port 8089
```

## Reproduce

Run from the repository root. Use fresh, isolated checkouts at the following revisions. The existing `vendor/llama.cpp` symlink and lean engines remain in place.

| Directory under vendor | Source | Revision |
| --- | --- | --- |
| `llama.cpp-master-next` | [ggml-org/llama.cpp](https://github.com/ggml-org/llama.cpp/commit/e5d71b5898c758d9eb3f5a1ab464c41848afb9e7) | `e5d71b5898c758d9eb3f5a1ab464c41848afb9e7` |
| `strata-nemochonk-cand` | [RubenTorney/Strata, open PR 10138](https://github.com/Niko1221/Strata/pull/10138) | `545158e5bb1efe057a134a6117883744731b8b47` plus [local patch](strata-spill.patch) |

Build once in clean checkouts. Skip this block when using the candidates already built here. The latest patch increases the PCIe warm-up to 256 copies. To reproduce the measured Strata build, change `warm < 256` to `warm < 64` in the patch before applying it. The 256-copy build compiled but has no inference result.

```bash
results=logs/results/nemochonk-20261218
ll=vendor/llama.cpp-master-next
nc=vendor/strata-nemochonk-cand
cmake -S "$ll" -B "$ll/build" -G Ninja -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=89 \
  -DGGML_CUDA_FA_ALL_QUANTS=OFF -DCMAKE_BUILD_TYPE=Release -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_WEBUI=OFF
cmake --build "$ll/build" -j10 --target llama-bench llama-server
git -C "$nc" apply "$PWD/$results/strata-spill.patch"
cmake -S "$nc/engine/src/nemochonk" -B "$nc/build" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=89
cmake --build "$nc/build" -j3
```

The harness takes the GPU lock, **stops the router for the duration of the run**, and restores it on exit if it was active. Run only when the router is idle. It prints the temporary output directory and the commands it runs. The directory holds environment snapshots, logs, timings and answer checks. The servers bind to loopback on ephemeral ports.

```bash
results=logs/results/nemochonk-20261218
export NEMO_MODEL=/mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf
bash "$results/run.sh" cpu cache cpu strata
```

Keep both shards together. Set `NEMO_MODEL` to shard 1 after any move. Strata requires writable local scratch directories supporting Linux `O_TMPFILE`. The runner uses `NC_SPILL_DIR` (default `$HOME`) and requires 40 GiB free there. The patched loader keeps six whole expert layers on the heap and puts the remaining 22 layers (35.0625 GiB) into temporary files. The kernel releases them on process exit. Without the patch or when calling the binary directly without `NC_SPILL_DIR`, the loader can allocate all 44.625 GiB of expert weights on the heap. Repeated cold starts write substantial data to SSD.

## Interpretation

One warm-up request precedes six measured prompts. The client checks only final answers and records engine-reported timings, end-to-end latency and process read bytes. Card memory includes desktop use and is sampled every half second. The probes exercise short chats with up to 96 generated tokens, low reasoning effort, a 2,048-token context and one slot. They do not establish sustained speed, long-context stability, tool use, vision or quality parity. No MTP head is present in these shards. Before promotion run the same-token teacher-forced quality comparison, reference rerun, ablations and long-context tests in the repository guide.

## Later the same day: OMNI-V4 and the prefill verdict

Everything above is the morning baseline (19.1 tok/s, 159 s load, 35 GiB SSD spill). The
engine work that followed is recorded in `sweep/`:

- `sweep/champ-v4/README.md` - the OMNI-V4 championship sweep (8 arms, clean idle box).
  `v4_10c_cg` (10 P-cores, `--cuda-graph 1`, calibrated `.eprof`, `NC_EVICT_DENSE_CACHE=1`
  after expert placement) settles at **50.17 tok/s** steady with a 7.0 s / 0.68 GiB cold load;
  `v4_mtp2` (`--mtp-depth 2`, `NC_MTP_VRAM_SLOTS=16`) peaks at **67.25 tok/s** at 67.5% mean
  draft acceptance. Raw per-arm ledgers and configs are under `sweep/champ-v4/<arm>/`.
- `sweep/prefill-ab/README.md` - why prefill is slow. Steady prefill is **~237-247 tok/s** at
  `--chunk 512` with `STRATA_PCIE_COLD_PREFILL=0`; the first prefill of a process is 2-3.4x
  slower (55% -> 72% VRAM hit ramp, cold page cache); chunks above 512 are worse; and the
  auto-selected PCIe->WMMA-TC cold lane is a regression (up to -66%). Prefill is bound by
  streaming 38.3 GiB of non-resident experts out of DDR5 at 17-18 GiB/s, not by the GPU.
  Serving recipe for this box: `--chunk 512`, `STRATA_PCIE_COLD_PREFILL=0`, 10 CPU threads.

Still outstanding before any promotion into `llama-swap.yaml`: the same-GGUF `llama.cpp` MTP
parity row, and the teacher-forced top-1 / KLD quality gate against `llama.cpp` f16 KV.
