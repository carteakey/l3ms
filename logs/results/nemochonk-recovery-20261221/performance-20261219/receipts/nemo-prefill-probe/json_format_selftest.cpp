// CPU-only JSON format self-test for nc_prefill_probe.cu (NOT the probe, NOT a GPU executable).
// Copies the probe's JSON assembly code verbatim with synthetic values, prints receipts,
// and is validated with python3 json.loads (see json-format-selftest.log).
// Wave 10 fix pass: covers review blockers B1 (early-stop exit/pass behavior, zero-pair sizes)
// and the receipt shapes the supervisor checks (stopped_early, stop_reason, pairs_completed,
// measurement_complete).
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

// ---- verbatim copies of the probe's helpers (nc_probe namespace) ----
static double median_of(std::vector<double> v) {
    std::sort(v.begin(), v.end());
    const size_t n = v.size();
    if (n == 0) return 0.0;
    if (n % 2 == 1) return v[n / 2];
    return 0.5 * (v[n / 2 - 1] + v[n / 2]);
}
static double spread_of(const std::vector<double>& v) {
    if (v.empty()) return 0.0;
    const auto mm = std::minmax_element(v.begin(), v.end());
    return *mm.second - *mm.first;
}
static double mean_of(const std::vector<double>& v) {
    if (v.empty()) return 0.0;
    double s = 0.0;
    for (double x : v) s += x;
    return s / (double)v.size();
}
static double min_of(const std::vector<double>& v) {
    return v.empty() ? 0.0 : *std::min_element(v.begin(), v.end());
}
static double max_of(const std::vector<double>& v) {
    return v.empty() ? 0.0 : *std::max_element(v.begin(), v.end());
}
static void json_f(std::string& j, const char* key, double v) {
    char b[64];
    std::snprintf(b, sizeof(b), "\"%s\": %.6f", key, v);
    j += b;
}
static void json_u64(std::string& j, const char* key, unsigned long long v) {
    char b[64];
    std::snprintf(b, sizeof(b), "\"%s\": %llu", key, v);
    j += b;
}
static void json_i(std::string& j, const char* key, long long v) {
    char b[64];
    std::snprintf(b, sizeof(b), "\"%s\": %lld", key, v);
    j += b;
}
static void json_bool(std::string& j, const char* key, bool v) {
    j += "\"" + std::string(key) + "\": " + (v ? "true" : "false");
}

// ---- verbatim copy of the probe's per-size object assembly (run_size), synthetic values ----
// pairs_completed: 8 = full, 3 = partial (stopped mid-size), 0 = stopped before any pair.
static std::string build_size_object(int pairs_completed, bool stop_mid_size) {
    const unsigned long long arena_bytes = 4194304ull;
    const int n_experts = 1;
    const unsigned long long tail_bytes = 851968ull;
    const bool exact_span_end = false;
    const unsigned long long mem_before = 49000000000ull, mem_after = 48000000000ull;
    const void* arena = (const void*)0x7f0000000000ull;
    const void* arena_dev = arena;
    const double host_memcpy_ms = 1.5, h2d_ms = 2.5, conv_dev_ms = 3.5;
    const double raw_bytes = 3342336.0;
    const int warmup = 2, pairs_req = 8;
    std::vector<double> direct_ms = {10.1, 10.3, 10.2, 10.4, 10.2, 10.3, 10.1, 10.2};
    std::vector<double> bounce_ms = {12.1, 12.3, 12.2, 12.4, 12.2, 12.3, 12.1, 12.2};
    direct_ms.resize(pairs_completed);
    bounce_ms.resize(pairs_completed);
    std::vector<double> deltas;
    for (size_t i = 0; i < direct_ms.size(); ++i) deltas.push_back(direct_ms[i] - bounce_ms[i]);
    std::string pairs_json;
    for (int p = 0; p < pairs_completed; ++p) {
        char rec[512];
        std::snprintf(rec, sizeof(rec),
                      "%s{\"pair\": %d, \"order\": \"%s\", \"direct_ms\": %.6f, \"bounce_ms\": %.6f, "
                      "\"delta_ms\": %.6f, \"direct_host_ms\": %.6f, \"bounce_host_ms\": %.6f}",
                      p ? ", " : "", p, (p % 2 == 0) ? "direct-first" : "bounce-first",
                      direct_ms[p], bounce_ms[p], deltas[p], 0.5, 1.5);
        pairs_json += rec;
    }
    const double med_d = median_of(direct_ms), med_b = median_of(bounce_ms);
    const double med_delta = median_of(deltas);
    const double direct_gbps = med_d > 0 ? raw_bytes / (med_d / 1000.0) / 1e9 : 0.0;
    const double bounce_gbps = med_b > 0 ? raw_bytes / (med_b / 1000.0) / 1e9 : 0.0;
    const bool measurement_complete = (pairs_completed == pairs_req);
    const size_t kGuardBytes = 256;

    std::string o;
    o += "{\n";
    o += "    "; json_u64(o, "arena_bytes", arena_bytes); o += ", ";
    json_i(o, "experts", n_experts); o += ", ";
    json_u64(o, "tail_bytes", tail_bytes); o += ", ";
    json_bool(o, "exact_span_end", exact_span_end); o += ",\n";
    o += "    "; json_u64(o, "mem_available_before_bytes", mem_before); o += ", ";
    json_u64(o, "mem_available_after_bytes", mem_after); o += ",\n";
    o += "    "; json_bool(o, "uva_identity", true); o += ", ";
    {
        char ptrs[128];
        std::snprintf(ptrs, sizeof(ptrs), "\"arena_host_ptr\": \"%p\", \"arena_dev_ptr\": \"%p\"",
                      arena, arena_dev);
        o += ptrs;
    }
    o += ",\n";
    o += "    \"parity\": {\"experts_tested\": " + std::to_string(n_experts) +
         ", \"mismatches\": 0, \"pass\": true},\n";
    o += "    \"components\": {";
    json_f(o, "host_memcpy_ms", host_memcpy_ms); o += ", ";
    json_f(o, "host_memcpy_gbps", host_memcpy_ms > 0 ? raw_bytes / (host_memcpy_ms / 1000.0) / 1e9 : 0.0); o += ", ";
    json_f(o, "h2d_ms", h2d_ms); o += ", ";
    json_f(o, "h2d_gbps", h2d_ms > 0 ? raw_bytes / (h2d_ms / 1000.0) / 1e9 : 0.0); o += ", ";
    json_f(o, "convert_from_device_ms", conv_dev_ms); o += ", ";
    json_f(o, "convert_from_device_gbps", conv_dev_ms > 0 ? raw_bytes / (conv_dev_ms / 1000.0) / 1e9 : 0.0);
    o += "},\n";
    o += "    \"pairs\": [" + pairs_json + "],\n";
    if (pairs_completed == 0) {
        // verbatim from the fixed probe: no summary statistics at all
        o += "    \"summary\": null,\n";
        o += "    \"summary_note\": \"stopped before any pair completed; no measurement\",\n";
    } else {
        o += "    \"summary\": {";
        json_i(o, "warmup", warmup); o += ", ";
        json_i(o, "pairs_requested", pairs_req); o += ", ";
        json_i(o, "pairs_completed", pairs_completed); o += ", ";
        json_f(o, "median_direct_ms", med_d); o += ", ";
        json_f(o, "median_bounce_ms", med_b); o += ", ";
        json_f(o, "median_delta_ms", med_delta); o += ", ";
        json_f(o, "mean_delta_ms", mean_of(deltas)); o += ", ";
        json_f(o, "spread_direct_ms", spread_of(direct_ms)); o += ", ";
        json_f(o, "spread_bounce_ms", spread_of(bounce_ms)); o += ", ";
        json_f(o, "min_delta_ms", min_of(deltas)); o += ", ";
        json_f(o, "max_delta_ms", max_of(deltas)); o += ", ";
        json_f(o, "direct_raw_read_gbps", direct_gbps); o += ", ";
        json_f(o, "bounce_full_path_gbps", bounce_gbps); o += ", ";
        json_f(o, "speedup_bounce_over_direct", med_d > 0 ? med_b / med_d : 0.0);
        o += "},\n";
    }
    o += "    \"measurement_complete\": " + std::string(measurement_complete ? "true" : "false") + ",\n";
    o += "    \"guards\": {\"device_guard_bytes_per_ring\": " + std::to_string(2 * kGuardBytes) +
         ", \"device_guards_intact\": true, \"host_tail_canary_intact\": true";
    if (stop_mid_size) o += ", \"stopped_mid_size\": true";
    o += "}\n";
    o += "  }";
    return o;
}

// ---- verbatim copy of the probe's top-level receipt assembly (write_json_and_exit, fixed) ----
static std::string build_receipt(const std::string& header_json, const std::string& sizes_json,
                                 bool stopped_early, const std::string& stop_reason,
                                 int exit_code) {
    std::string j;
    j += "{\n";
    j += header_json;
    j += "  \"sizes\": [" + sizes_json + "],\n";
    j += "  \"stopped_early\": " + std::string(stopped_early ? "true" : "false") + ",\n";
    j += "  \"stop_reason\": " + (stop_reason.empty() ? "null" : "\"" + stop_reason + "\"") + ",\n";
    j += "  \"errors\": [],\n";
    // fixed probe logic: pass requires exit 0 AND no early stop
    j += "  \"pass\": " + std::string((exit_code == 0 && !stopped_early) ? "true" : "false") + "\n}\n";
    return j;
}

int main() {
    std::string header;
    header += "  \"schema\": \"nc-prefill-probe/1\",\n";
    header += "  \"probe\": \"nc_prefill_probe\",\n";
    header += "  \"generated_utc\": \"2026-12-20T00:00:00Z\",\n";
    header += "  \"hostname\": \"selftest\",\n";
    header += "  \"device\": {\"name\": \"Synthetic GPU\", \"capability\": \"8.9\", "
              "\"total_global_mem_bytes\": 12000000000, \"driver_version\": 57000, \"runtime_version\": 13500},\n";
    header += "  \"hashes\": {\"binary_sha256\": \"0000\"},\n";

    struct Case { const char* name; std::string text; };
    std::vector<Case> cases;
    // 1: full pass, two complete sizes
    cases.push_back({"case1_full_pass",
        build_receipt(header, build_size_object(8, false) + ",\n  " + build_size_object(8, false),
                      false, "", 0)});
    // 2: early stop with exit 9 (the fixed behavior)
    cases.push_back({"case2_stopped_exit9",
        build_receipt(header, build_size_object(3, true), true,
                      "stop_after_secs exceeded during size index 3", 9)});
    // 3: defense-in-depth: stopped_early with exit 0 must still be pass=false
    cases.push_back({"case3_stopped_exit0_defense",
        build_receipt(header, build_size_object(8, false), true, "stop between sizes", 0)});
    // 4: size stopped before ANY pair completed: summary must be null, no zero-valued medians
    cases.push_back({"case4_zero_pairs",
        build_receipt(header, build_size_object(0, true), true,
                      "stop_after_secs exceeded during size index 0", 9)});
    // 5: partial pairs (0 < completed < requested): summary present but measurement_complete=false
    cases.push_back({"case5_partial_pairs",
        build_receipt(header, build_size_object(3, true), true,
                      "stop_after_secs exceeded during size index 1", 9)});
    // 6: empty sizes array
    cases.push_back({"case6_empty", build_receipt(header, "", false, "", 0)});

    for (size_t i = 0; i < cases.size(); ++i) {
        std::printf("---%s---\n%s", cases[i].name, cases[i].text.c_str());
        if (i + 1 < cases.size()) std::printf("\n");
    }
    return 0;
}
