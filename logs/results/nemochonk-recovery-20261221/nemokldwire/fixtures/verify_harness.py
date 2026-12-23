#!/usr/bin/env python3
"""Assert receipts from the synthetic end-to-end harness runs."""
import hashlib
import json
from pathlib import Path
import sys

RUNS = Path(sys.argv[1])
PROFILE = Path(sys.argv[2])
ORIGINAL_SHA = Path(sys.argv[3]).read_text().split()[0]


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def fields(path):
    result = {}
    for line in path.read_text().splitlines():
        if ": " in line:
            key, value = line.split(": ", 1)
            result[key] = value
    return result


def rc(name):
    return int((RUNS / name / "rc").read_text().strip())


assert rc("control") == 0 and rc("arm") == 0
assert rc("mismatch") != 0 and rc("profile-write") != 0
assert hashlib.sha256(PROFILE.read_bytes()).hexdigest() == ORIGINAL_SHA
print(f"PASS frozen source stayed byte-identical: sha256={ORIGINAL_SHA}")

for name in ("control", "arm"):
    harness = fields(RUNS / name / "result/harness.txt")
    before = harness["expert_profile_before_sha256"]
    after = harness["expert_profile_after_sha256"]
    assert len(before) == 64 and before == after, (name, before, after)
    assert harness["expert_profile_source_before_sha256"] == ORIGINAL_SHA
    assert harness["expert_profile_source_after_sha256"] == ORIGINAL_SHA
    assert harness["expert_profile_unchanged"] == "yes"
    assert harness["expert_profile_readonly"] == "1"
    for chunk in (0, 1):
        assert harness[f"expert_profile_after_chunk_{chunk}_sha256"] == before
    print(f"PASS {name} per-arm profile hashes: before=after={before}; chunks 0/1 unchanged")

control_rows = rows(RUNS / "control/result/kld.jsonl")
arm_rows = rows(RUNS / "arm/result/kld.jsonl")
assert len(control_rows) == 2 and control_rows[0]["label"] == "older-row"
assert len(arm_rows) == 1
control, arm = control_rows[-1], arm_rows[0]
assert arm["paired_label"] == "control", arm
assert arm["discordant_b"] == 1 and arm["discordant_c"] == 0, arm
assert arm["paired_positions"] == 6, arm
assert arm["tokens_sha256_16"] == control["tokens_sha256_16"]
assert arm["paired_with"].endswith("control/result/kld.jsonl"), arm
print("PASS harness multi-row pairing: older row ignored; control vs arm b=1 c=0 n=6")
print(f"PASS paired token digest: {arm['tokens_sha256_16']}")

mismatch_log = (RUNS / "mismatch/run.log").read_text()
assert "different token streams" in mismatch_log, mismatch_log
print("PASS harness mismatched token digest refused before README generation")
assert not (RUNS / "mismatch/result/README.md").exists()

write_log = (RUNS / "profile-write/run.log").read_text()
assert "refusing later chunks" in write_log, write_log
write_harness = fields(RUNS / "profile-write/result/harness.txt")
assert write_harness["expert_profile_after_chunk_0_sha256"] != write_harness["expert_profile_before_sha256"]
print("PASS deliberate write despite NC_EPROF_READONLY=1 refused after chunk 0")

launches = rows(RUNS / "candidate-launches.jsonl")
assert len(launches) == 7, len(launches)
assert all(row["readonly"] == "1" for row in launches), launches
print("PASS fake-exec launch receipts: 7/7 candidate processes received NC_EPROF_READONLY=1")
