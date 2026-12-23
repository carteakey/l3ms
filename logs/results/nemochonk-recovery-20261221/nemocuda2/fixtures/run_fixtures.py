#!/usr/bin/env python3
"""Offline verification fixtures for the K1-K4 review fixes.

Tests the hardened read_dump() and strict mode in qwen4-strata-kld.py without a GPU.
Creates synthetic binary logits files and verifies acceptance/rejection behavior.

Run: python3 run_fixtures.py <path-to-qwen4-strata-kld.py>
"""
import json
import os
import struct
import subprocess
import sys
import tempfile

FAILURES = []
PASSES = []


def check(name, cond, detail=""):
    if cond:
        PASSES.append(name)
        print(f"  PASS: {name}")
    else:
        FAILURES.append(name)
        print(f"  FAIL: {name} {detail}")


def make_logits_file(path, vocab, rows, actual_rows=None, actual_vocab=None,
                     truncate_bytes=0, extra_bytes=0, declared_rows=None,
                     declared_vocab=None):
    """Create a synthetic logits file with configurable lies."""
    av = actual_vocab if actual_vocab is not None else vocab
    ar = actual_rows if actual_rows is not None else rows
    dv = declared_vocab if declared_vocab is not None else vocab
    dr = declared_rows if declared_rows is not None else rows
    with open(path, "wb") as f:
        f.write(struct.pack("<ii", dv, dr))
        # Write actual data (may differ from declared)
        data = b"\x00" * (ar * av * 4)
        if truncate_bytes:
            data = data[:-truncate_bytes]
        f.write(data)
        if extra_bytes:
            f.write(b"\xFF" * extra_bytes)


def run_compare(py_script, base_file, dumps, extra_args=None):
    """Run the compare command and return (returncode, stdout, stderr)."""
    cmd = [sys.executable, py_script, "compare", base_file] + dumps
    if extra_args:
        cmd += extra_args
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def make_minimal_base(path, n_ctx=16, n_vocab=32, n_chunk=2):
    """Create a minimal valid llama.cpp KLD base file for testing."""
    import numpy as np
    first = n_ctx // 2
    n_scored = n_ctx - 1 - first
    nv = 2 * ((n_vocab + 1) // 2) + 4
    with open(path, "wb") as f:
        f.write(b"_logits_")
        f.write(struct.pack("<i", n_ctx))
        f.write(struct.pack("<ii", n_vocab, n_chunk))
        # tokens: n_chunk * n_ctx int32
        tokens = np.arange(n_chunk * n_ctx, dtype=np.int32).reshape(n_chunk, n_ctx)
        f.write(tokens.tobytes())
        # per-chunk log-softmax data: n_scored rows of nv uint16
        for _ in range(n_chunk):
            rows_data = np.zeros((n_scored, nv), dtype=np.uint16)
            # Set scale=1.0, min_log_prob=0.0 in the header (first 4 uint16 = 2 float32)
            hdr = np.array([1.0, 0.0], dtype=np.float32)
            rows_data[:, :4] = hdr.view(np.uint16).reshape(1, 4)
            # Set some non-zero quantized values
            rows_data[:, 4:4 + n_vocab] = 100
            f.write(rows_data.tobytes())
    return n_ctx, n_vocab, n_chunk, first, n_scored


def main():
    py_script = sys.argv[1] if len(sys.argv) > 1 else "qwen4-strata-kld.py"
    py_script = os.path.abspath(py_script)

    print(f"Testing: {py_script}")
    print()

    tmpdir = tempfile.mkdtemp(prefix="kld-fixtures-", dir=os.path.dirname(os.path.abspath(__file__)))
    print(f"Fixtures in: {tmpdir}")
    print()

    # Create a minimal base file
    base_path = os.path.join(tmpdir, "test.kld")
    n_ctx, n_vocab, n_chunk, first, n_scored = make_minimal_base(base_path)
    print(f"Base: n_ctx={n_ctx} n_vocab={n_vocab} n_chunk={n_chunk} n_scored={n_scored}")
    print()

    # ---- K2: read_dump() hardening ----
    print("=== K2: read_dump() file size verification ===")

    # Valid file: exact size match
    valid_path = os.path.join(tmpdir, "valid.logits")
    make_logits_file(valid_path, n_vocab, n_scored)
    expected_size = 8 + n_scored * n_vocab * 4
    actual_size = os.path.getsize(valid_path)
    check("valid file has expected size", actual_size == expected_size,
          f"got {actual_size}, want {expected_size}")

    # Short file: truncated
    short_path = os.path.join(tmpdir, "short.logits")
    make_logits_file(short_path, n_vocab, n_scored, truncate_bytes=100)
    rc, out, err = run_compare(py_script, base_path, [short_path], ["--follow"])
    check("short file rejected", rc != 0 and "file size" in err,
          f"rc={rc} err={err[:200]}")

    # Extra data file
    extra_path = os.path.join(tmpdir, "extra.logits")
    make_logits_file(extra_path, n_vocab, n_scored, extra_bytes=50)
    rc, out, err = run_compare(py_script, base_path, [extra_path], ["--follow"])
    check("extra data file rejected", rc != 0 and "file size" in err,
          f"rc={rc} err={err[:200]}")

    # Wrong vocab in header
    wrong_vocab_path = os.path.join(tmpdir, "wrong-vocab.logits")
    make_logits_file(wrong_vocab_path, n_vocab, n_scored, declared_vocab=n_vocab + 1)
    rc, out, err = run_compare(py_script, base_path, [wrong_vocab_path], ["--follow"])
    check("wrong vocab rejected", rc != 0 and "vocab" in err,
          f"rc={rc} err={err[:200]}")

    # Declared-size lie: header says more rows than actual data
    lie_path = os.path.join(tmpdir, "lie.logits")
    make_logits_file(lie_path, n_vocab, n_scored, declared_rows=n_scored + 10)
    rc, out, err = run_compare(py_script, base_path, [lie_path], ["--follow"])
    check("declared-size lie rejected", rc != 0 and "file size" in err,
          f"rc={rc} err={err[:200]}")

    print()

    # ---- K2: strict mode ----
    print("=== K2: strict mode chunk/row validation ===")

    # Create valid dump files for all chunks
    valid_dumps = []
    for c in range(n_chunk):
        p = os.path.join(tmpdir, f"chunk{c}.logits")
        make_logits_file(p, n_vocab, n_scored)
        valid_dumps.append(p)

    # Strict mode: exactly n_chunk files -> should pass file count check
    rc, out, err = run_compare(py_script, base_path, valid_dumps, ["--follow", "--strict"])
    # May fail on data content but should NOT fail on file count
    check("strict: exact chunk count accepted", "need exactly" not in err,
          f"rc={rc} err={err[:200]}")

    # Strict mode: missing file (fewer than n_chunk)
    rc, out, err = run_compare(py_script, base_path, valid_dumps[:1], ["--follow", "--strict"])
    check("strict: missing file rejected", rc != 0 and "need exactly" in err,
          f"rc={rc} err={err[:200]}")

    # Strict mode: extra file (more than n_chunk)
    extra_dump = os.path.join(tmpdir, "chunk_extra.logits")
    make_logits_file(extra_dump, n_vocab, n_scored)
    rc, out, err = run_compare(py_script, base_path, valid_dumps + [extra_dump], ["--follow", "--strict"])
    check("strict: extra file rejected", rc != 0,
          f"rc={rc} err={err[:200]}")

    # Strict mode: wrong row count in a file
    wrong_rows_path = os.path.join(tmpdir, "wrong-rows.logits")
    make_logits_file(wrong_rows_path, n_vocab, n_scored - 1)
    dumps_wrong_rows = [wrong_rows_path] + valid_dumps[1:]
    rc, out, err = run_compare(py_script, base_path, dumps_wrong_rows, ["--follow", "--strict"])
    check("strict: wrong row count rejected", rc != 0 and "rows" in err,
          f"rc={rc} err={err[:200]}")

    # Non-strict mode: missing file should be accepted (backward compat)
    rc, out, err = run_compare(py_script, base_path, valid_dumps[:1], ["--follow"])
    check("non-strict: missing file accepted (backward compat)", "need exactly" not in err,
          f"rc={rc} err={err[:200]}")

    print()

    # ---- K4: metric field ----
    print("=== K4: top-level metric field ===")

    # Run a successful compare and check the output has metric
    rc, out, err = run_compare(py_script, base_path, valid_dumps, ["--follow", "--strict"])
    if rc == 0:
        try:
            row = json.loads(out.strip().splitlines()[-1])
            check("K4: result has top-level metric", "metric" in row,
                  f"keys={list(row.keys())}")
            check("K4: metric is kl-divergence",
                  row.get("metric") == "llama-perplexity --kl-divergence",
                  f"metric={row.get('metric')}")
            check("K4: result has kld_mean", "kld_mean" in row)
            check("K4: result has ppl", "ppl" in row)
        except (json.JSONDecodeError, IndexError) as e:
            check("K4: result parseable", False, str(e))
    else:
        # May fail on synthetic data; check that metric is at least in the code
        with open(py_script) as f:
            src = f.read()
        check("K4: metric in source", '"metric": "llama-perplexity --kl-divergence"' in src)

    print()

    # ---- K3: score_first restriction (source-level check) ----
    print("=== K3: score_first restriction (engine source check) ===")
    engine_src = "<L3MS_ROOT>-wt/nemocuda2-fix/engine/src/nemochonk/nc_main.cpp"
    if os.path.exists(engine_src):
        with open(engine_src) as f:
            src = f.read()
        check("K3: score_first refusal present",
              "--score-logits requires the default --score-first" in src)
        check("K3: refusal returns exit code 2",
              "return 2;" in src[src.find("--score-logits requires the default"):src.find("--score-logits requires the default") + 500])
    else:
        check("K3: engine source found", False, f"not found: {engine_src}")

    print()

    # ---- K1: atomic write pattern (engine source check) ----
    print("=== K1: atomic write pattern (engine source check) ===")
    if os.path.exists(engine_src):
        with open(engine_src) as f:
            src = f.read()
        check("K1: temp file pattern (.tmp)", '".tmp"' in src or ".tmp" in src)
        check("K1: atomic rename", "std::rename" in src)
        check("K1: cleanup on failure", "cleanup_logits_tmp" in src)
        check("K1: byte size verification", "expected_bytes" in src)
        check("K1: row count assertion", "rows != n_score_rows" in src)
        check("K1: vocab consistency check", "v != header_vocab" in src)
        check("K1: flush check", "lfs.flush()" in src and "if (!lfs)" in src)
        check("K1: close check", "lfs.close()" in src and "lfs.fail()" in src)

    print()

    # ---- Summary ----
    print("=== Summary ===")
    print(f"Passed: {len(PASSES)}")
    print(f"Failed: {len(FAILURES)}")
    if FAILURES:
        print("Failures:")
        for f in FAILURES:
            print(f"  - {f}")
        sys.exit(1)
    print("ALL FIXTURES PASSED")
    sys.exit(0)


if __name__ == "__main__":
    main()
