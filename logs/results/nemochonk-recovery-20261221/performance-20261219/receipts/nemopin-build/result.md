> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/receipts/nemopin-build/result.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Isolated decode-candidate build — result (seat nemopin)

CPU-only build of the recovered decode miss-fetch candidate in a persistent isolated sm_89
worktree, per dispatch `disp-018`. No GPU use, no engine/model/CUDA executable was run,
`llama-swap` was never started or stopped (remained `inactive` throughout), CPU governor untouched
(`powersave` before and after), no commits or pushes, no other worker's files touched.

## Paths

- Worktree (detached at `545158e5bb1efe057a134a6117883744731b8b47`):
  `<L3MS_ROOT>-wt/nemochonk-decode-port` (created fresh; path did not exist before)
- Build dir: `<L3MS_ROOT>-wt/nemochonk-decode-port/build-decode`
- Binaries:
  - `<L3MS_ROOT>-wt/nemochonk-decode-port/build-decode/strata-nemochonk`
  - `<L3MS_ROOT>-wt/nemochonk-decode-port/build-decode/nc_unit_test`
- Evidence dir: `<L3MS_ROOT>/.local/nemochonk-recovery/performance-20261219/receipts/nemopin-build/`
  (`omni-v4.diff`, `git-status-short.txt`, `candidate-diff-sha256.txt`, `candidate-apply-stat.txt`,
  `binary-sha256.txt`, `candidate-symbols.txt`, `df-before.txt`, `df-after.txt`, `build.log`,
  `run-build.sh`, `tmp/` used as TMPDIR/TEMP/TMP)

## Hashes

| Item | Value |
|---|---|
| Live source HEAD (`src-pre`) | `545158e5bb1efe057a134a6117883744731b8b47` (matches dispatch) |
| Baseline diff (`git diff HEAD` in live `src-pre` and in worktree after omni-v4 apply) | `5ffaa30a5116e465eda7cc3fd60d0715756a96c06800bd811a251e772de64284` (matches dispatch; worktree reproduction byte-identical) |
| `omni-v4.diff` file (saved from live `git diff HEAD`, 3422 lines) | `5ffaa30a5116e465eda7cc3fd60d0715756a96c06800bd811a251e772de64284` |
| Candidate patch file (`nemopin/strata-decode-prefetch.patch`) | `4cff1e844799dadb848782f0513f6a49ffdaebe664677ffeb1c558d65b0d2fce` (matches recovery record) |
| Candidate diff (worktree `git diff HEAD` after both applies) | `0c2e4c393767ed0d8edec233b71439c1e2cafe95d2e8ac8ab93b89ce3b752f61` |
| `strata-nemochonk` binary | `84981ec6d7e9d0820290a62941bd3a422b5cd87dfaac71b890ee3263ec4d1fb9` (7,564,648 B) |
| `nc_unit_test` binary | `880d7ee0b54046d907c42e1c13071bf0c201685d3aa0a92e25258909f6d24c6b` (6,556,184 B) |

Untracked files in live `src-pre`: **0** (`git status --short` = 10 modified tracked files only,
same set as at dispatch; saved in `git-status-short.txt`). No stop condition triggered.

## Procedure and return codes

1. Read `performance-20261219/PLAN.md`, `THEORY.md`, `best-config.json` and the recovered
   `nemopin/strata-decode-prefetch.md` + patch. Reference binary noted as reference-only
   (`src-pre/build-pre/strata-nemochonk`, SHA `035dbdf0…`, needs a fresh paired control per PLAN).
2. Recorded live identity (above); saved `omni-v4.diff` and `git status --short`; 0 untracked files.
3. `git worktree add --detach <L3MS_ROOT>-wt/nemochonk-decode-port 545158e5…` → rc 0,
   clean checkout at the required HEAD.
4. `git apply --check` + `git apply omni-v4.diff` in the worktree → rc 0; worktree
   `git diff HEAD | sha256sum` = `5ffaa30a…` (byte-identical reproduction of the live dirty state).
5. `git apply --check` + `git apply strata-decode-prefetch.patch` → rc 0;
   `git apply --stat`: 4 files, **+764/-6** (`nc_kernels.cuh` +27, `nc_kernels.cu` +181,
   `nc_engine.hpp` +3, `nc_engine.cu` +559/-6) — identical to the original delivery
   (saved in `candidate-apply-stat.txt`).
6. Configure (exact command, rc `CMAKE-EXIT=0`):
  ```
   cmake -S <L3MS_ROOT>-wt/nemochonk-decode-port/engine/src/nemochonk \
         -B <L3MS_ROOT>-wt/nemochonk-decode-port/build-decode -G Ninja \
         -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=89 \
         -DCMAKE_CUDA_COMPILER=/opt/cuda/bin/nvcc
   ```
   (CUDA 13.5.79, host GCC 16.2.1; `TMPDIR`/`TEMP`/`TMP` pointed at the evidence `tmp/` dir.)
7. Build (rc `NINJA-EXIT=0`, script rc `SCRIPT-EXIT=0`):
  ```
   ninja -C <L3MS_ROOT>-wt/nemochonk-decode-port/build-decode all -j6
   ```
   Complete log saved as `build.log` (14/14 targets: all objects incl. the patched
   `nc_engine.cu.o` / `nc_kernels.cu.o`, `libnemochonk_core.a`, `strata-nemochonk`,
   `nc_unit_test`).
8. Verified both binaries exist; SHA-256 above; `nm` on `strata-nemochonk` confirms the candidate
   symbols are linked: `k_miss_fetch_convert`, `nc_miss_claim_gpu`, `nc_miss_fetch_convert_gpu`,
   `NcEngine::Impl::setup_miss_fetch_resources` (saved in `candidate-symbols.txt`).

## Warnings and disk state

- Build warnings: 5 total, all pre-existing third-party `stb_image.h` #550-D "set but never used"
  notes (same as the original src-pre build); **no warnings from the candidate code**.
- Disk (`df -hlT`, saved before/after): `/home` btrfs 462G, 45G avail before and after (91%);
  `<DEV_ROOT>` ext4 238G, 9.8G avail before and after (96%). No concerning change; the worktree and
  build live on `/home`.

## Untouched confirmation

- Live `src-pre` after the build: HEAD `545158e5…`, `git diff HEAD` SHA `5ffaa30a…`, 10 modified
  files, 0 untracked — identical to the pre-build record. No live source, serving config, or other
  worker's files were edited.
- `llama-swap`: `inactive` before, during, and after (never started/stopped). CPU governor:
  `powersave` before and after (never changed). No commit, push, or dispatch performed.

## Tests NOT run (explicit)

- **All engine and GPU tests**: `strata-nemochonk` and `nc_unit_test` were built but **not
  executed** (hard limit: no CUDA executable may run in this assignment). This includes the native
  unit tests, default-off parity, and every runtime check.
- No model load, no inference, no benchmark, no quality gate (top-1/KLD), no PCIe probe, no
  first-boot receipt check (`[nc] pin_experts:` / `[nc] decode_miss_overlap:` lines unverified at
  runtime).
- The candidate's runtime behavior (claim readback, zero-copy fetch kernel, pinning receipts,
  eligible-layer count, `map` vs `alloc` mode behavior on Linux read-only mappings) is
  **compile-verified only**; per PLAN/THEORY the first boot must prove the selected pinning mode and
  eligible-layer count before any speed row is trusted, and the overlap is inert during CUDA graph
  capture (`--cuda-graph 0` required for mechanism measurement).
- Static safety review (PLAN step 1) and all GPU-window steps (unit tests, parity, mechanism arms,
  quality gate) remain for the supervisor's later approved window.

## Supervisor handoff

Candidate binary ready at the path above (SHA `84981ec6…`). Suggested first GPU-window checks per
PLAN: fresh paired OMNI-V4 control from the reference binary, then candidate with `--cuda-graph 0`,
`NC_RAW_MMAP_EXPERTS=1 NC_PIN_EXPERTS_GB=<budget> NC_DECODE_GPU_MISS_OVERLAP=1`, watching for the
`[nc] pin_experts:` / `[nc] decode_miss_overlap:` receipts, `gpu_miss_fetches` vs
`cpu_expert_misses` in stats, MemAvailable ≥ 8 GiB throughout, and bitwise-identical fetched
conversions before any speed claim.
