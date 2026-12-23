#!/usr/bin/env python3
"""Static offline checks for the clean and live-incremental engine patches."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
patch = (ROOT / "eprof-readonly.patch").read_text()
added = [line for line in patch.splitlines() if line.startswith("+") and not line.startswith("+++")]
assert any("NC_EPROF_READONLY" in line for line in added)
assert any("comp=%d rate_n=%d" in line for line in added)
assert not any("<csignal>" in line or "autosave_expert_profile" in line for line in added), added
assert patch.count("--- a/engine/src/nemochonk/") == 2
print("PASS clean engine patch adds read-only guard and comp=/rate_n= only; no csignal/autosave addition")

relative = "engine/src/nemochonk/nc_http_server.hpp"
clean_http = (ROOT / "work/src-v3" / relative).read_bytes()
live_http = (ROOT / "baseline/src-pre" / relative).read_bytes()
assert clean_http == live_http
print("PASS clean logging result is byte-identical to the existing src-pre HTTP logging split")

engine_rel = "engine/src/nemochonk/nc_engine.cu"


def unload_prefix(root):
    text = (root / engine_rel).read_text()
    start = text.index("void NcEngine::unload() {")
    end = text.index("    impl_->eprof_counts.clear();", start)
    return text[start:end]


clean_unload = unload_prefix(ROOT / "work/src-v3")
live_unload = unload_prefix(ROOT / "work/src-pre")
assert clean_unload == live_unload
assert "std::atoi(eprof_readonly) == 1" in clean_unload
assert "} else {\n        flush_expert_profile();\n    }" in clean_unload
assert clean_unload.index("NC_EPROF_READONLY") < clean_unload.index("impl_->eprof_path.clear()")
print("PASS clean and live engine variants have the identical guarded unload prefix; default else still flushes")

incremental = (ROOT / "eprof-readonly-live-incremental.patch").read_text()
assert "nc_engine.cu" in incremental and "nc_http_server.hpp" not in incremental
assert "NC_EPROF_READONLY" in incremental
print("PASS live src-pre incremental contains only the missing read-only guard")
