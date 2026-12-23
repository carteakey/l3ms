#!/usr/bin/env python3
"""Generate synthetic fixtures for NemoChonk bench tests.

All fixtures are lightweight (no model-sized data). Written to fixtures/.
"""
import json
import sys
from pathlib import Path

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def write_fixture(name: str, data: any) -> Path:
    path = FIXTURES_DIR / name
    path.write_text(json.dumps(data, indent=2) + "\n")
    return path


def make_arm(arm_id, load_mode="auto", prefetch="1", graph="0",
             prompt_ns=None, steady_tg=None):
    """Build a synthetic arm summary entry."""
    if prompt_ns is None:
        prompt_ns = {"pp512": 509, "pp2048": 2191, "pp4096": 4096}
    if steady_tg is None:
        steady_tg = [28.0, 29.0, 30.0, 31.0]
    pp = {}
    for label, pn in prompt_ns.items():
        pp[label] = [
            {"prompt_n": pn, "pp_tps": 100.0 + i * 50, "tg_tps": 25.0 + i}
            for i in range(3)
        ]
    return {
        "arm": arm_id,
        "startup_s": 20.0,
        "peak_vram_mib": 11000,
        "min_ram_mib": 48000,
        "exact": "6/6",
        "short_tg_med": 25.0,
        "steady_tg": steady_tg,
        "steady_mean": sum(steady_tg) / len(steady_tg),
        "pp": pp,
    }


def main():
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)

    # Fixture 1: valid run2-style summary (auto load mode, correct prompt lengths)
    run2_valid = [
        make_arm("chonk_nomtp_ub512", prompt_ns={"pp2048": 2048}),
        make_arm("chonk_nomtp_ub4096",
                 prompt_ns={"pp512": 512, "pp2048": 2048, "pp4096": 4096}),
        make_arm("chonk_mtp2_q2k", prompt_ns={"pp2048": 2048}),
        make_arm("chonk_mtp2_nopref", prompt_ns={"pp2048": 2048}),
    ]
    write_fixture("run2_valid.json", run2_valid)

    # Fixture 2: valid run3-style summary (mixed auto/pinned, correct prompt lengths)
    run3_valid = [
        make_arm("chonk_cpushare25_ub512", prompt_ns={"pp2048": 2048}),
        make_arm("chonk_cpushare25_ub4096",
                 prompt_ns={"pp512": 512, "pp2048": 2048, "pp4096": 4096}),
        make_arm("chonk_pinned_ub4096",
                 prompt_ns={"pp512": 512, "pp2048": 2048, "pp4096": 4096},
                 steady_tg=[45.0, 49.0, 50.0, 51.0]),
    ]
    write_fixture("run3_valid.json", run3_valid)

    # Fixture 3: 4325-vs-4096 mismatch (the historical bug)
    run_mismatch = [
        make_arm("chonk_nomtp_ub4096",
                 prompt_ns={"pp512": 509, "pp2048": 2191, "pp4096": 4325}),
    ]
    write_fixture("run_4325_mismatch.json", run_mismatch)

    # Fixture 4: missing fields (nulls that must remain unknown, not zero)
    run_missing = [
        {
            "arm": "chonk_sparse",
            "startup_s": None,
            "peak_vram_mib": None,
            "min_ram_mib": None,
            "exact": None,
            "short_tg_med": None,
            "steady_tg": [],
            "steady_mean": None,
            "pp": {},
        },
    ]
    write_fixture("run_missing_fields.json", run_missing)

    # Fixture 5: experiment with auto/pinned identity collision (must be refused)
    exp_collision = {
        "schema_version": 1,
        "name": "collision-test",
        "workload": {
            "corpus": "test.txt",
            "template": "test.jinja",
            "prefill_labels": [4096],
            "prefill_target_chars": {"4096": 15800},
            "decode_tokens": 384,
            "warmups": 6,
            "measured_decodes": 6,
            "temperature": 0.0,
            "seed": 42,
            "require_actual_prompt_tokens": {"pp4096": 4096},
            "prompt_length_tolerance": 0,
        },
        "arms": [
            {
                "id": "A",
                "load_mode": "auto",
                "env": {"LLAMA_NEMOCHONK_MOE_PREFETCH": "0",
                        "LLAMA_MOE_CACHE_IN_GRAPH": "0",
                        "LLAMA_NEMOCHONK_GDP3": "compact"},
                "runtime_identity": "auto:gdp3-compact:prefetch-0:graph-0",
            },
            {
                "id": "B",
                "load_mode": "none",
                "env": {"LLAMA_NEMOCHONK_MOE_PREFETCH": "0",
                        "LLAMA_MOE_CACHE_IN_GRAPH": "0",
                        "LLAMA_NEMOCHONK_GDP3": "compact"},
                # Deliberately wrong: same identity as auto arm
                "runtime_identity": "auto:gdp3-compact:prefetch-0:graph-0",
            },
        ],
    }
    write_fixture("exp_identity_collision.json", exp_collision)

    # Fixture 6: experiment with mismatched workload hash
    exp_bad_hash = {
        "schema_version": 1,
        "name": "bad-hash-test",
        "workload": {
            "corpus": "test.txt",
            "template": "test.jinja",
            "prefill_labels": [4096],
            "prefill_target_chars": {"4096": 15800},
            "decode_tokens": 384,
            "warmups": 6,
            "measured_decodes": 6,
            "temperature": 0.0,
            "seed": 42,
            "require_actual_prompt_tokens": {"pp4096": 4096},
            "prompt_length_tolerance": 0,
            "_computed_hash": "deadbeefdeadbeefdeadbeefdeadbeefdeadbeefdeadbeefdeadbeefdeadbeef",
        },
        "arms": [],
    }
    write_fixture("exp_bad_workload_hash.json", exp_bad_hash)

    # Fixture 7: experiment with prompt length mismatch in definition
    exp_bad_prompt = {
        "schema_version": 1,
        "name": "bad-prompt-test",
        "workload": {
            "corpus": "test.txt",
            "template": "test.jinja",
            "prefill_labels": [4096],
            "prefill_target_chars": {"4096": 15800},
            "decode_tokens": 384,
            "warmups": 6,
            "measured_decodes": 6,
            "temperature": 0.0,
            "seed": 42,
            "require_actual_prompt_tokens": {"pp4096": 4325},
            "prompt_length_tolerance": 0,
        },
        "arms": [],
    }
    write_fixture("exp_bad_prompt_length.json", exp_bad_prompt)

    # Fixture 8: valid minimal experiment for dry-run
    exp_valid = {
        "schema_version": 1,
        "name": "valid-dryrun-test",
        "workload": {
            "corpus": "test.txt",
            "template": "test.jinja",
            "prefill_labels": [512, 2048, 4096],
            "prefill_target_chars": {"512": 1950, "2048": 7900, "4096": 15800},
            "decode_tokens": 384,
            "warmups": 6,
            "measured_decodes": 6,
            "temperature": 0.0,
            "seed": 42,
            "require_actual_prompt_tokens": {"pp512": 512, "pp2048": 2048, "pp4096": 4096},
            "prompt_length_tolerance": 0,
        },
        "constraints": {"vram_mib": 12288, "context": 6144},
        "arms": [
            {
                "id": "S",
                "label": "serving-repro",
                "load_mode": "auto",
                "cache_mode": "default",
                "env": {"LLAMA_NEMOCHONK_GDP3": "compact",
                        "LLAMA_NEMOCHONK_MOE_PREFETCH": "1",
                        "LLAMA_MOE_CACHE_IN_GRAPH": None},
                "args": ["-c", "6144", "--load-mode", "auto"],
                "runtime_identity": "auto:gdp3-compact:prefetch-1:graph-default",
            },
            {
                "id": "A",
                "label": "host-baseline",
                "load_mode": "auto",
                "cache_mode": "host",
                "env": {"LLAMA_NEMOCHONK_GDP3": "compact",
                        "LLAMA_NEMOCHONK_MOE_PREFETCH": "0",
                        "LLAMA_MOE_CACHE_IN_GRAPH": "0"},
                "args": ["-c", "6144", "--load-mode", "auto"],
                "runtime_identity": "auto:gdp3-compact:prefetch-0:graph-0",
            },
            {
                "id": "B",
                "label": "pinned-no-graph",
                "load_mode": "none",
                "cache_mode": "host",
                "env": {"LLAMA_NEMOCHONK_GDP3": "compact",
                        "LLAMA_NEMOCHONK_MOE_PREFETCH": "0",
                        "LLAMA_MOE_CACHE_IN_GRAPH": "0"},
                "args": ["-c", "6144", "--load-mode", "none"],
                "runtime_identity": "pinned:gdp3-compact:prefetch-0:graph-0",
            },
        ],
        "adjacent_comparisons": [
            {"from": "S", "to": "A", "measures": "default vs host baseline"},
            {"from": "A", "to": "B", "measures": "load mode"},
        ],
    }
    write_fixture("exp_valid_dryrun.json", exp_valid)

    print(f"Wrote 8 fixtures to {FIXTURES_DIR}")
    for f in sorted(FIXTURES_DIR.glob("*.json")):
        print(f"  {f.name} ({f.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
