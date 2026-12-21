> Sanitized archive of `.local/nemochonk-recovery/next-20261219/bench/README.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# NemoChonk Wave 2 Benchmark Harness

Declarative experiment definition, dry-run adapter, and offline replay tool for the
NemoChonk pinning investigation. CPU-only. No builds, no inference, no GPU work.

## Recovery notice

This is a recovery session for `task-025`. The previous terminal `t13h`
was released accidentally at 2026-12-19 22:46 UTC before any output directory was
created. No partial deliverables were lost. This session continues the original
brief at `.local/nemochonk-recovery/next-20261219/wave2-briefs/nemoquant-bench.md`.

## Contents

| File | Purpose |
|---|---|
| `experiment.json` | Declarative S/A/B/C/D arm definition for the first approved GPU window |
| `dryrun_adapter.py` | Validates experiment.json and emits the arm plan without executing |
| `replay_offline.py` | Replays run2/run3 summaries offline; flags prompt-length mismatches |
| `make_fixtures.py` | Generates 8 synthetic test fixtures (lightweight, no model data) |
| `run_tests.py` | Automated test suite (10 groups, 17 assertions) |
| `verification.log` | Exact commands and results from the verification pass |
| `fixtures/` | Synthetic JSON fixtures for tests |
| `tmp/` | TMPDIR/TEMP/TMP redirect target (empty after tests) |

## Usage

### Dry-run the experiment definition

```bash
cd .local/nemochonk-recovery/next-20261219/bench
TMPDIR=$PWD/tmp TEMP=$PWD/tmp TMP=$PWD/tmp python3 dryrun_adapter.py experiment.json
```

Emits the full arm plan as JSON. Fields that can only be known at runtime
(executable SHA-256, model shard hashes, profile fingerprint, actual templated
prompt tokens) are marked `"unknown"`. Exit code 0 = valid, 1 = refused.

### Replay historical summaries offline

```bash
# Single summary with prompt-length checking
python3 replay_offline.py /path/to/summary.json --label pp4096 --expected-tokens 4096

# Compare run2 vs run3
python3 replay_offline.py --run2 .../run2/summary.json --run3 .../run3/summary.json
```

Preserves source summaries byte-for-byte (records SHA-256). Reports which fields
reproduce offline and which are not comparable. Flags any case where actual
`prompt_n` differs from the label's implied token count.

### Run the test suite

```bash
TMPDIR=$PWD/tmp TEMP=$PWD/tmp TMP=$PWD/tmp python3 run_tests.py
```

## Experiment format

`experiment.json` follows this structure:

- **`source_identities`** — expected HEAD and working-diff SHA-256 for vendor trees.
  Verified before implementation; drift stops the work.
- **`constraints`** — VRAM, RAM, context, batch, cache, KV type, PCIe minimums.
- **`workload`** — corpus, template, prefill labels, decode tokens, warmups,
  measured decodes, temperature, seed. Includes `require_actual_prompt_tokens`
  which maps each pp label to its required actual token count.
- **`arms[]`** — each arm has `id`, `load_mode`, `cache_mode`, `env`, `args`,
  and `runtime_identity`. The runtime identity encodes load mode
  (`auto:` vs `pinned:`), GDP3 mode, prefetch state, and graph-lookup state.
  Auto and pinned arms under the same profile MUST have distinct identities.
- **`adjacent_comparisons[]`** — control-candidate-control pairs (S→A, A→B, B→C, C→D).
- **`skip_rules[]`** — conditions under which arms are skipped (e.g. insufficient RAM).
- **`quality_gate`** — reference, noise floor, KLD threshold, chunk count.

## Runtime identity format

```
{auto|pinned}:gdp3-{compact|...}:prefetch-{0|1}:graph-{0|1|default}
```

- `auto` = `--load-mode auto` (launcher decides)
- `pinned` = `--load-mode none` (fully pinned)
- `graph-default` = `LLAMA_MOE_CACHE_IN_GRAPH` unset (null in JSON)

Two arms that share a profile fingerprint but differ in load mode must never
share a runtime identity. The adapter refuses identity collisions.

## Refusal cases

The adapter and replay tool refuse:

1. **Mismatched workload hash** — the `_computed_hash` field doesn't match the
   hash computed from workload parameters.
2. **Mismatched actual prompt length** — e.g. 4,325 actual tokens under a
   `pp4096` label. Both in experiment definitions and in replayed summaries.
3. **Output directory already contains a run** — prevents accidental overwrite.
4. **Attempt to overwrite an existing result** — same as above, enforced at
   the directory level.
5. **Auto/pinned identity collision** — two arms with different load modes
   sharing one `runtime_identity` string.

## The 4,325-vs-4,096 regression

Historical run2 and run3 summaries recorded `prompt_n: 4325` under the `pp4096`
label. The label implies 4,096 tokens; the actual templated prompt produced
4,325. Similar drift exists for `pp2048` (2,191 actual) and `pp512` (509 actual).

The replay tool flags every occurrence. The experiment definition requires
exact token counts (`prompt_length_tolerance: 0`) and the adapter refuses
definitions where the label and required token count disagree.

Located original examples:
- `logs/results/nemochonk-20261218/chonk-ab/run2/summary.json` — `chonk_nomtp_ub4096` pp4096: 4325
- `logs/results/nemochonk-20261218/chonk-ab/run3/summary.json` — `chonk_cpushare25_ub4096` and `chonk_pinned_ub4096` pp4096: 4325
- Raw logs confirm: `run2/chonk_nomtp_ub4096/chonk_nomtp_ub4096.log:191` etc.

## Limits

- **No execution.** The dry-run adapter emits a plan only. It does not launch
  servers, allocate GPU memory, or run inference.
- **Runtime fields are `unknown`.** Executable paths, SHA-256 hashes, model
  shard hashes, effective environment, and profile fingerprints must be captured
  by the launcher at runtime. The dry-run cannot fabricate them.
- **Legacy summaries lack identity fields.** run2/run3 summaries do not record
  executable SHA-256, effective env, load mode (as structured data), workload
  hash, or profile fingerprint. These are reported as not comparable.
- **Load mode is inferred from arm name** in legacy replays (`pinned` → `none`,
  `nomtp`/`mtp2`/`cpushare` → `auto`). This is a heuristic, not a recorded fact.
- **Lightweight fixtures only.** No model-sized data. All fixtures are small
  synthetic JSON files.

## Reuse on a second model

To adapt for a different model:

1. Copy `experiment.json` and update `source_identities`, `constraints`,
   `workload.corpus`, `workload.template`, and arm `args`.
2. Update `runtime_identity` strings to match the new engine's env vars.
3. The adapter, replay tool, and test suite are model-agnostic. Only the
   fixture generator (`make_fixtures.py`) needs new arm names.
