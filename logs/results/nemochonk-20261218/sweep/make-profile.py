#!/usr/bin/env python3
"""Turn NemoChonk expert-hit counts into the profile the engine preloads.

Format (engine-side, nc_engine.cu:695-717 read_eprof_file / 699 write_eprof_file):

    char     magic[8]  = "NCEPROF1"
    uint32   n_layers             // cfg.num_moe_layers (28)
    uint32   n_experts            // cfg.num_experts   (512)
    uint64   counts[n_layers * n_experts]   // layer-major

The engine already round-trips this file itself, so no patch is needed to dump counts:

  * load      nc_engine.cu:3933-3934  resolve path, read into impl_->eprof_counts
  * placement nc_engine.cu:4000-4002  hot_ptr -> sort experts, hottest fill VRAM slots first
              (nc_engine.cu:1328-1330 and 1883-1885 do the sorting)
  * count     nc_engine.cu:2351 and 2453  ++profile_hits[e] on every routed lookup
  * merge     nc_engine.cu:3017-3034  at unload: merged = merged*7/8 + run_hits, written if any
              hit was recorded. NcEngine eng is a local at nc_main.cpp:688, so the destructor
              writes the file on a clean exit (SIGTERM from probe.py included).

Where the file lands, from resolve_eprof_path (nc_engine.cu:674-684) and --expert-profile:
  --expert-profile off            no file at all
  --expert-profile PATH           PATH
  --expert-profile auto (default) <model_dir>/nemochonk.eprof for a directory,
                                  <model>.eprof for a file (so shard 1 + ".eprof")
Set an explicit PATH in a sweep arm so nothing is written next to the weights.

This script merges one or more of those files (repeat runs, or a run per arm) into a single
profile, optionally keeps only the top-K experts per layer, and writes both formats:

usage: make-profile.py OUT.eprof RUN1.eprof [RUN2.eprof ...] [--top-k K] [--csv OUT.csv]
"""

import struct
import sys

MAGIC = b"NCEPROF1"


def read(path):
    with open(path, "rb") as handle:
        blob = handle.read()
    if len(blob) < 16 or blob[:8] != MAGIC:
        raise ValueError(f"{path}: not an NCEPROF1 file")
    n_layers, n_experts = struct.unpack_from("<II", blob, 8)
    want = n_layers * n_experts
    body = blob[16:]
    if len(body) != want * 8:
        raise ValueError(f"{path}: expected {want * 8} count bytes, found {len(body)}")
    counts = list(struct.unpack_from(f"<{want}Q", body, 0))
    return n_layers, n_experts, counts


def write(path, n_layers, n_experts, counts):
    tmp = path + ".tmp"
    with open(tmp, "wb") as handle:
        handle.write(MAGIC)
        handle.write(struct.pack("<II", n_layers, n_experts))
        handle.write(struct.pack(f"<{len(counts)}Q", *counts))
    import os
    os.replace(tmp, path)


def main(argv):
    if len(argv) < 3:
        sys.exit(__doc__.strip().splitlines()[-1])
    out, inputs, top_k, csv_out = argv[1], [], 0, None
    rest = argv[2:]
    i = 0
    while i < len(rest):
        if rest[i] == "--top-k":
            i += 1
            top_k = int(rest[i])
        elif rest[i] == "--csv":
            i += 1
            csv_out = rest[i]
        else:
            inputs.append(rest[i])
        i += 1

    total = None
    n_layers = n_experts = 0
    for path in inputs:
        nl, ne, counts = read(path)
        if total is None:
            n_layers, n_experts, total = nl, ne, [0] * (nl * ne)
        elif (nl, ne) != (n_layers, n_experts):
            sys.exit(f"{path}: {nl}x{ne} does not match {n_layers}x{n_experts}")
        for idx, value in enumerate(counts):
            total[idx] += value

    # Top-K per layer: keep the hot set, drop the rest to a deterministic minimum so the
    # preload order stays stable and stale experts cannot win a tie.
    kept = n_layers * n_experts
    if top_k > 0:
        kept = 0
        for layer in range(n_layers):
            base = layer * n_experts
            order = sorted(range(n_experts), key=lambda e: total[base + e], reverse=True)
            for rank, expert in enumerate(order):
                if rank < top_k:
                    kept += 1
                    continue
                total[base + expert] = 1 if total[base + expert] else 0

    write(out, n_layers, n_experts, total)
    print(f"wrote {out}: {n_layers} moe layers x {n_experts} experts, {kept} kept hot"
          f"{f' (top-{top_k}/layer)' if top_k else ''}")

    if csv_out:
        with open(csv_out, "w") as handle:
            handle.write("layer,expert,hits\n")
            for layer in range(n_layers):
                base = layer * n_experts
                for expert in range(n_experts):
                    handle.write(f"{layer},{expert},{total[base + expert]}\n")
        print(f"wrote {csv_out}")


if __name__ == "__main__":
    try:
        main(sys.argv)
    except (OSError, ValueError) as error:
        sys.exit(f"make-profile: {error}")
