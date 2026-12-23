import unittest

from bench_parser import ARMS, MATCHED, check_routing, parse_arm

PIN = "[nc] pin_experts: mode=alloc budget=8.00 GiB pinned=8.00 GiB in 1 range(s); 5/28 MoE layer(s) eligible"
ARMED = ("[nc] prefill_direct_pin: ARMED allocator=cudaHostAlloc(Mapped|Portable) "
         "arena=8.00 GiB UVA=identity-ok ram_floor=8.0 GiB covered=5/28 layer(s)")
DIRECT = "[nc-prefill-direct-stats] direct_experts=2 direct_bytes=20 fallback_experts=7 fallback_bytes=70"
OUT = "\n".join(["| Mode | GPUs | Prompt (tok) | Gen (tok) | pp (tok/s) | tg (tok/s) | VRAM Hit% | Promotes |",
                 "|---|---:|---:|---:|---:|---:|---:|---:|"] +
                [f"| Base | 1 | 2048 | 1 | {rate}.00 | 30.00 | 100.0% | 999 |"
                 for rate in (1, 9999, 101, 104, 103, 102, 105, 106, 107, 108)])


def fixture(arm):
    if arm not in MATCHED:
        return "[nc] loaded\n"
    lines = [ARMED, PIN] if arm == "A3" else [PIN]
    for i in range(10):
        lines += [f"[nc-bench-prefill] pp_n=2048 rep={i}",
                  f"[nc-miss-stats] lookups=100 vram_hits={80-i} peer_hits=0 "
                  f"cpu_misses={20+i} gpu_fetches=0 promotions=0"]
        if arm == "A3":
            lines.append(DIRECT)
    return "\n".join(lines) + "\n"


class ParserTests(unittest.TestCase):
    def test_all_arms_and_positional_join(self):
        for arm in ARMS:
            result = parse_arm(arm, OUT, fixture(arm))
            self.assertEqual([result[k] for k in ("median", "min", "max", "spread")],
                             [104.5, 101, 108, 7])
            self.assertAlmostEqual(result["spread_pct"], 700 / 104.5)
            rows = result["repeats"]
            self.assertEqual([r["rep"] for r in rows], list(range(2, 10)))
            self.assertEqual(rows[1]["pp_tps"], 104)
            self.assertEqual(rows[1].get("cpu_misses"), 23 if arm in MATCHED else None)
            self.assertEqual("direct_experts" in rows[1], arm == "A3")

    def reject(self, err, out=OUT, arm="A3"):
        with self.subTest(arm=arm, tail=err[-100:]), self.assertRaises(ValueError):
            parse_arm(arm, out, err)

    def test_missing_duplicate_and_nonadjacent_receipts(self):
        lines = fixture("A3").splitlines(keepends=True)
        for index in (2, 3, 4, 11, 12, 13, -3, -2, -1):
            line = lines[index]
            for replacement in ("", line * 2):
                changed = lines.copy()
                changed[index] = replacement
                self.reject("".join(changed))
        self.reject(fixture("A3").replace("rep=2\n", "rep=2\nnoise\n"))
        self.reject(fixture("A3").replace(DIRECT, "\n" + DIRECT))
        self.reject("".join(lines[:-3]))

    def test_marker_spelling_pp_and_rep(self):
        err = fixture("A3")
        for bad in ("[nc-bench] pp=2048 rep=2", "[nc-bench-prefill] pp=2048 rep=2",
                    "[nc-bench-prefill] pp_n=512 rep=2", "[nc-bench-prefill] pp_n=2048 rep=3"):
            self.reject(err.replace("[nc-bench-prefill] pp_n=2048 rep=2", bad))
        self.reject(err.replace("rep=2", "rep=x").replace("rep=3", "rep=2").replace("rep=x", "rep=3"))

    def test_control_contamination_and_missing_control_misses(self):
        for arm in set(ARMS) - {"A3"}:
            self.reject(fixture(arm) + DIRECT, arm=arm)
        self.reject(fixture("A2b-pre"), arm="Ref-start")
        self.reject(PIN + "\n", arm="A2b-post")

    def test_failures_even_with_all_rows(self):
        for bad in ("[bench] skipping pp=2048 + tg=1 > ctx=2048", "BENCH ERROR (pp): failed",
                    "BENCH ERROR (tg): failed", "[nc] prefill_direct_pin: FAIL-CLOSED: abort",
                    "[nc] prefill_direct_pin: direct converter launch FAILED for expert 1",
                    "[nc] pin_experts: alloc mode clamped to 7.50 GiB"):
            self.reject(bad + "\n" + fixture("A3"))
            self.reject(fixture("A3"), OUT + "\n" + bad)

    def test_load_receipts(self):
        for old, new in ((PIN, ""), (PIN, PIN + "\n" + PIN), (ARMED, ""), ("arena=8", "arena=7"),
                         ("pinned=8", "pinned=6"), ("ram_floor=8", "ram_floor=4")):
            self.reject(fixture("A3").replace(old, new))

    def test_rows_and_streams(self):
        err = fixture("A3")
        for bad in ("", OUT.rsplit("\n", 1)[0], OUT + "\n" + OUT, OUT.replace("Base", "MTP"),
                    OUT.replace("2048", "512"), OUT.replace("101.00", "0.00"),
                    OUT.replace("108.00", "nan"), OUT + "\n" + err):
            self.reject(err, bad)

    def test_counter_rules(self):
        err = fixture("A3")
        for old, new in (("direct_experts=2", "direct_experts=0"), ("direct_bytes=20", "direct_bytes=0"),
                         ("fallback_experts=7", "fallback_experts=2"), ("cpu_misses=26", "cpu_misses=25"),
                         ("peer_hits=0", "peer_hits=1"), ("gpu_fetches=0", "gpu_fetches=1"),
                         ("fallback_bytes=70", "fallback_bytes=-1"), ("promotions=0", "promotions=0 promotions=1")):
            self.reject(err.replace(old, new))
        # Equality is allowed, as is the strict inequality in the ordinary fixture.
        parse_arm("A3", OUT, err.replace("fallback_experts=7", "fallback_experts=18", 1))
        self.reject(err.replace("fallback_experts=7", "fallback_experts=19", 1))
        self.reject(err.replace("fallback_experts=7", "fallback_experts=30"))

    def test_routing(self):
        arms = [parse_arm(a, OUT, fixture(a)) for a in MATCHED]
        check_routing(*arms)
        for arm in arms:
            arm["repeats"][-1]["cpu_misses"] += 1
            with self.assertRaisesRegex(ValueError, "rep 9"):
                check_routing(*arms)
            check_routing(*arms, max_delta=1)
            arm["repeats"][-1]["cpu_misses"] -= 1


if __name__ == "__main__":
    unittest.main()
