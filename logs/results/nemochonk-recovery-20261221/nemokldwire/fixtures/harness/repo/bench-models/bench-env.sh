# CPU-only fixture stubs: no lock, router, GPU, or service is touched.
require_heavy_slot() { return 0; }
require_router_down() { return 0; }
bench_engine_build() { printf 'synthetic-cpu-fixture\n'; }
