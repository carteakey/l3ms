> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/takeover-20261220/driver/README.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 10 five-arm prefill bracket driver

`run_prefill_bracket.py` integrates the existing command manifest, bench-log
parser, and exact-hash teacher-forced receipt validator. It does not modify those
components. Python bytecode writing is disabled for imported components.

## Scope and current evidence

- Default mode is a non-launching dry run. It creates no output directory, reads
  no model/binary/profile inputs, acquires no lock, and performs no live
  router/GPU/governor checks.
- The delivered verification is synthetic CPU testing plus a CLI dry run only.
  No engine, model, unit binary, probe, scorer, GPU job, or service operation was
  run for this delivery.
- The live execution path has not been exercised. Real execution remains blocked
  until the supervisor supplies every gate below. No throughput, top-1, or KLD
  result is claimed.

## Offline verification

From this directory:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest -v test_driver.py
PYTHONDONTWRITEBYTECODE=1 python3 -B run_prefill_bracket.py \
  --dry-run --out dry-run-plan > dry-run.json 2> dry-run.log
```

The tests cover arm order and exact command/environment shape, private profile
paths, managed-environment removal, positional row/repeat association, warmup
discard, missing and duplicate receipts, stream separation, direct-line
presence/absence, conservation bounds, attribution investigation, clamp and
FAILED receipts, 5/28 coverage, UVA/frac/cold ARMED identity, routing divergence,
control drift, exact-hash quality receipts, supervisor evidence, and RAM
boundaries. Temporary fixtures are created only beneath this directory and are
removed after each test.

## Five arms and parsed identities

Fresh processes run sequentially in this order:

| Driver arm | Parser arm | Binary | Pinned load |
|---|---|---|---|
| `ref_start` | `Ref-start` | reference | no |
| `matched_pre` | `A2b-pre` | candidate | yes |
| `direct` | `A3` | candidate | yes |
| `matched_post` | `A2b-post` | candidate | yes |
| `ref_end` | `Ref-end` | reference | no |

Every command uses the reviewed pp2048/tg1/ten-repeat shape with `--ctx 2176`,
`--chunk 128`, `--cuda-graph 0`, and a distinct private `profile.eprof`. MTP and
lookup flags are absent. `direct` adds only `NC_PREFILL_DIRECT_PIN=1` to the
matched environment. Reference arms leave miss stats and pinned/direct settings
unset. `NC_EPROF_SAVE` is unset everywhere.

The child environment is rebuilt from the allowlist `PATH`, `HOME`, `LANG`,
`LC_ALL`, `TMPDIR`, and `LD_LIBRARY_PATH`; arbitrary inherited variables and all
managed NemoChonk overrides are removed before the arm environment is applied.

Expected binary identities:

- Reference: `035dbdf0aa47933b3da06ff63af0bbc070ce3ecdad4173ef097b84a75a6a82e4`
- Candidate: `36abc9cf61a9de1c6da205e2a97f54f35af43ac75c1aecb2bfe9a836b56d0f5a`

The frozen master is
`performance-20261219/frozen-nemochonk-calibrated.eprof`. Execute preflight
requires its hash to equal the original source profile hash. Every arm receives
an exclusively created private copy; initial/final private hashes and
before/after master hashes are recorded. The master itself is never passed to an
engine.

## RAM policy

This dispatch overrides the older 8 GiB harness floor:

- **12,288 MiB (12 GiB) MemAvailable is required at every guard sample**, including
  before profile staging, before load, every 0.5 s during an arm, after load, and
  after the arm.
- **16,384 MiB (16 GiB) is required immediately before each pinned-arena load**:
  `matched_pre`, `direct`, and `matched_post`.
- Quality receipts are validated by the existing module and then checked again
  against this stricter dispatch policy. Mechanism-quality arms must also show at
  least 16 GiB before load.
- A violation aborts the arm/bracket. Cleanup sends SIGTERM and drains the process
  group. SIGKILL after the grace period is permitted only for the RAM guard; any
  other incomplete cleanup is explicitly recorded.

The 0.5 s watchdog is a sampled guard, not a claim of continuous measurement
between samples. Offline before/after host samples are in `memory-before.txt` and
`memory-after.txt`.

The 16 GiB pinned-load check is a minimum gate, not a guarantee that the following
samples will pass. An 8 GiB arena plus the 12 GiB continuing floor implies roughly
20 GiB of practical pre-load headroom; starting near 16 GiB can trip the watchdog
immediately after pinning and correctly abort the arm.

On a non-RAM timeout or exception, failure of the SIGTERM drain is recorded as
`cleanup_incomplete` and no SIGKILL is sent, as the brief requires. The supervisor
must inspect for and clean up any orphaned engine before a rerun or router restart;
this live cleanup path remains untested. Interruptions mark the arm invalid and
write `ABORTED.json` before the outer lock is released.

## Pre-registered comparison thresholds

The authoritative reviews did not supply numerical routing-noise or matched-control
drift allowances. The driver therefore records fail-closed defaults in `plan.json`
before any arm starts:

- Routing: maximum per-repeat range of `cpu_misses` across `matched_pre`, `direct`,
  and `matched_post` is **0**.
- Matched-control drift: **0.0%**, using
  `100 * abs(post - pre) / ((post + pre) / 2)` on median pp_tps.

A supervisor may supply different values only while building the pre-execution
plan:

```bash
--routing-max-delta N --matched-control-drift-pct X
```

The values and rationale are written to `plan.json` and hashed before preflight or
results exist. They must not be tuned after seeing arm data. Exact defaults can
make a real noisy bracket inconclusive; that is intentional fail-closed behavior.

Routing divergence makes the comparison `invalid`. Excess matched-control drift
makes it `inconclusive`. Otherwise `direct` must have a higher median pp_tps than
both matched controls for `pass`; a lower/equal median gives `fail`. Reference arms
provide drift context only. A single passing bracket is not a reproduced win and
never authorizes serving promotion.

## Supervisor-only execution contract

Real execution requires all of the following before the first arm:

1. A specific approved GPU window and outer `/tmp/inference-hillclimb.lock`.
2. `supervisor-evidence.json` in this directory, containing:
   - `gpu_window_approved: true` and a nonempty `approval_reference`;
   - `review_pass: true`;
   - `native_pass` and `bench_smoke_pass`, each set to the exact candidate SHA;
   - `probe_pass: true`, or `probe_pass: false` with a nonempty
     `supervisor_waiver_reason`.
3. Exact reference/candidate binary hashes and matching frozen/source profile
   hashes.
4. Passing execute-mode `default.json` and `mechanism.json` receipts from
   `teacher_forced_prefill.py`, bound to those exact binary hashes, valid plans,
   token/position identities, private profiles, and the dispatch RAM floors.
   Dry-run, missing, running, aborted, stale, or wrong-hash receipts refuse startup.
5. Live `llama-swap.service` state `inactive`, total GPU memory at most 1 GiB, no
   compute client other than `kwin_wayland`, and all CPU governors `performance`.
6. The RAM checks above before every arm and throughout every process.

Example shape only, not evidence:

```json
{
  "gpu_window_approved": true,
  "approval_reference": "supervisor approval receipt ID",
  "review_pass": true,
  "native_pass": "36abc9cf61a9de1c6da205e2a97f54f35af43ac75c1aecb2bfe9a836b56d0f5a",
  "bench_smoke_pass": "36abc9cf61a9de1c6da205e2a97f54f35af43ac75c1aecb2bfe9a836b56d0f5a",
  "probe_pass": true
}
```

Only after separate authorization and independent review:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -B run_prefill_bracket.py \
  --execute --out runs/APPROVED_RUN_ID
```

Add pre-registered threshold overrides to this command if the supervisor has
selected numerical allowances. The default quality receipt directory is
`performance-20261219/receipts/nemo-prefill-quality`; `--quality-receipt-dir` can
select another reviewed receipt root. Supervisor evidence must remain inside this
driver directory.

## Output schema

Every output path is forced beneath this driver directory and must not already
exist, including as a symlink.

```text
<out>/
├── plan.json                 pre-registered commands, env, hashes, thresholds
├── preflight.json            identities, quality evidence, live state
├── partial-summary.json      updated after each valid arm
├── summary.json              completed evaluation, or
├── ABORTED.json              failure and completed arm receipts
└── <arm>/
    ├── profile.eprof         exclusive private copy
    ├── preflight.json        per-arm manifest evidence
    ├── stdout.log            table stream, captured separately
    ├── stderr.log            marker/receipt stream, captured separately
    └── result.json           identity, RAM, I/O, parsing, errors, valid
```

Each arm receipt records argv and managed env, binary hashes before/after,
initial/final private-profile hashes, master hashes before/after, return code,
stdout/stderr hashes, RAM samples and minimum, before/after-load `/proc/<pid>/io`
where available, peak GPU memory where sampling works, and parsed repeats 2–9.
Parsed results include per-repeat pp_tps/counters and median/min/max/spread.

`summary.json` adds per-repeat routing divergence, matched-control drift,
reference drift context, direct-versus-both-control comparisons, final identity
hashes, `status`, `pass`, `reproduction_required: true`, and
`serving_promotion_authorized: false`.
