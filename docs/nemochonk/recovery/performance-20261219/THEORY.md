> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/THEORY.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Decode-miss transport bounds

## Geometry

- The model has 28 MoE layers and 512 routed experts per layer.
- One expert pair is 3,342,336 bytes, or 3.1875 MiB, including MXFP4 data and scales.
- One layer's two raw expert spans total about 1.59 GiB.
- All 28 layers total 44.625 GiB of routed experts.

## Transfer cost

At an achieved 25 GB/s PCIe rate, one expert pair needs about 134 microseconds:

`3,342,336 bytes / 25,000,000,000 bytes/s = 133.7 us`.

Two claims need about 267 microseconds. Three need about 401 microseconds. These are transport times only. They exclude synchronization, conversion, cache misses, and kernel launch overhead.

## Existing bound is not a hard ceiling

The older serialized estimate was about 39 t/s. OMNI-V4 already measured 50.17 t/s because residency, caching, and overlap invalidate that serialized model.

The earlier dense GPU estimate was about 10.1 ms per token at 455.8 GB/s. It is also not a complete ceiling because it omits expert traffic, attention, recurrent state, synchronization, and host work.

## Candidate mechanism

The candidate claims up to three missing experts per layer-step and fetches their raw rows on `copy_stream` while the GDP mixer and shared FFN run.

The useful question is empirical:

- Can one or two claims hide under the post-router overlap window?
- Do three or more claims spill past that window?
- Does moving misses from CPU AVX2 to GPU fetch reduce total step time?
- Does the eligible-layer count match the pinning budget?

No t/s gain is assumed before measurement. The required evidence is a paired speed delta plus `gpu_miss_fetches`, hit rate, output checks, and quality-gate results.

## Memory constraint

`alloc` pinning spends host RAM directly. `map` pinning registers existing mmap ranges but can fail or stall on Linux read-only mappings. The first boot must prove the selected mode and eligible-layer count before any speed row is trusted.
