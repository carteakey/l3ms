#!/usr/bin/env python3
"""Generate and validate standardized L3MS experiment reports under logs/results/.

Works for both structured private-router A/B runs (compare_ada.py / bench_ada.sh)
and any generic benchmark or run.log experiment. Enforces the 5-part README
structure and the 3-place documentation rule (dated evidence + model living page
+ adastrata ADA_FIXES.md when applicable).
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

MODEL_PAGES: dict[str, str] = {
    "nemochonk": "docs/nemochonk-95b-a7b-internal.md",
    "qwen38": "docs/qwen38-flash-next-internal.md",
    "inkling": "docs/inkling-2-mini-optimization.md",
    "qwen4": "docs/qwen4-35b-a3b-internal.md",
    "gemma": "docs/gemma-4-26b-internal.md",
    "glimmer": "docs/muse-glimmer-1-5-30b-internal.md",
    "deepseek": "docs/deepseek-v41-flash-1214-internal.md",
    "hy4": "docs/hy4-1-flash-internal.md",
}

ADA_FIXES_REL = Path("vendor/adastrata-integration/docs/ADA_FIXES.md")

EVIDENCE_SUFFIXES = (".jsonl", ".env", ".log", ".csv", ".patch", ".tsv")

REQUIRED_SECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Pin & Setup", re.compile(r"(?im)^##\s+(?:1\.\s*)?(?:Pin|Setup|Hardware|Context)|^\s*-\s*\*\*Hardware:")),
    ("Measured Results", re.compile(r"(?im)^##\s+(?:2\.\s*)?(?:Measured|Bracketed|Results|Benchmark)")),
    ("Mechanism / Why", re.compile(r"(?im)^##\s+(?:3\.\s*)?(?:Mechanism|Why\b)")),
    ("Verdict & Revisit", re.compile(r"(?im)^##\s+(?:4\.\s*)?Verdict")),
    ("Serving Impact", re.compile(r"(?im)^##\s+(?:5\.\s*)?Serving Impact|Serving unchanged|Rollback")),
)


def _extract_hot_slots(engine_log: Path) -> int | None:
    if not engine_log.is_file():
        return None
    text = engine_log.read_text(encoding="utf-8", errors="replace")
    for pat in (
        r"POOL\s+(\d+)\s+exact-size hot slots",
        r"expert cache\s+(\d+)\s+slots",
        r"(\d+)\s*/\s*\d+\s+experts in VRAM",
    ):
        m = re.search(pat, text)
        if m:
            return int(m.group(1))
    return None


def _extract_min_free_vram(arm_dir: Path) -> int | None:
    vram_file = arm_dir / "vram"
    if not vram_file.is_file():
        return None
    vals = [int(tok) for tok in vram_file.read_text(encoding="utf-8", errors="replace").split() if tok.isdigit()]
    return min(vals) if vals else None


def _extract_link(arm_dir: Path) -> dict[str, float | None]:
    link_file = arm_dir / "link.json"
    if not link_file.is_file():
        return {"pinned": None, "engine": None}
    try:
        data = json.loads(link_file.read_text(encoding="utf-8"))
        return {"pinned": data.get("pinned"), "engine": data.get("engine")}
    except (OSError, json.JSONDecodeError):
        return {"pinned": None, "engine": None}


def _extract_env_summary(env_file: Path) -> str:
    if not env_file.is_file():
        return "TODO: capture via bench-models/bench-env.sh --frontmatter"
    kv: dict[str, str] = {}
    for line in env_file.read_text(encoding="utf-8", errors="replace").splitlines():
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            kv[k.strip()] = v.strip().strip('"')
    parts = [kv[k] for k in ("GPU_NAME", "CPU_GOVERNOR", "MEM_AVAIL_MIB", "KERNEL") if kv.get(k)]
    return ", ".join(parts) if parts else f"recorded in `{env_file.name}`"


def parse_compare_ada_run(source_dir: Path) -> list[dict[str, object]]:
    """Parse arms.jsonl + arms/<tag>/* from a compare_ada.py / bench_ada.sh run."""
    arms_jsonl = source_dir / "arms.jsonl"
    if not arms_jsonl.is_file():
        run_log = source_dir / "run.log"
        if run_log.is_file():
            json_lines = [ln for ln in run_log.read_text(encoding="utf-8", errors="replace").splitlines() if ln.startswith("{")]
            if not json_lines:
                return []
            rows = [json.loads(ln) for ln in json_lines]
        else:
            return []
    else:
        rows = [json.loads(ln) for ln in arms_jsonl.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]

    by_arm: dict[str, list[dict[str, object]]] = {}
    for row in rows:
        by_arm.setdefault(str(row["tag"]), []).append(row)

    arm_order = list(by_arm.keys())
    baseline_digests: dict[str, str] = {}
    if arm_order:
        for r in by_arm[arm_order[0]]:
            if r.get("digest"):
                baseline_digests[str(r["label"])] = str(r["digest"])

    summaries: list[dict[str, object]] = []
    for idx, tag in enumerate(arm_order):
        arm_rows = by_arm[tag]
        arm_dir = source_dir / "arms" / tag
        probes = [float(r["tps"]) for r in arm_rows if str(r["label"]).startswith("probe") and r.get("tps") is not None]
        notes = next((r for r in arm_rows if r.get("label") == "notes"), None)
        checks = {
            str(r["label"]): bool(r.get("ok"))
            for r in arm_rows
            if r.get("label") in ("notes", "image", "recovery", "history")
        }
        matched = sum(
            1
            for r in arm_rows
            if str(r["label"]) in baseline_digests and str(r.get("digest", "")) == baseline_digests[str(r["label"])]
        )
        total_prompts = len(baseline_digests)
        link = _extract_link(arm_dir)
        summaries.append(
            {
                "tag": tag,
                "hot_slots": _extract_hot_slots(arm_dir / "engine.log"),
                "tg_steady_mean": round(statistics.mean(probes), 2) if probes else None,
                "notes_ttft": notes.get("ttft") if notes else None,
                "notes_tokens": notes.get("pt") if notes else None,
                "min_free_mib": _extract_min_free_vram(arm_dir),
                "link_pinned": link["pinned"],
                "link_engine": link["engine"],
                "hash_matched": matched,
                "hash_total": total_prompts,
                "is_baseline": idx == 0,
                "checks_ok": all(checks.values()) if checks else True,
            }
        )
    return summaries


def render_report(
    title: str,
    model: str | None,
    source_rev: str,
    candidate_desc: str,
    hw_summary: str,
    arm_summaries: list[dict[str, object]],
    adastrata: bool,
    tag: str | None,
) -> str:
    lines: list[str] = [f"# {title}", ""]
    lines.append("## 1. Pin & Setup")
    lines.append("")
    lines.append(f"- **Source / Tag:** `{tag or source_rev}`")
    lines.append(f"- **Hardware & Power State:** {hw_summary}")
    lines.append(f"- **Model / Profile:** `{model or 'TODO: profile id'}`")
    lines.append(f"- **Baseline vs Candidate:** {candidate_desc}")
    lines.append("")
    lines.append("## 2. Measured Results")
    lines.append("")
    if arm_summaries:
        lines.append(
            "| Arm | Hot slots | Steady decode (tok/s) | Long TTFT (s) | Min free VRAM (MiB) | Link (pinned / engine GB/s) | Response hashes | Checks |"
        )
        lines.append("|---|---:|---:|---:|---:|---|---|---|")
        for s in arm_summaries:
            slots = f"{s['hot_slots']:,}" if s["hot_slots"] is not None else "—"
            tg = f"**{s['tg_steady_mean']:.2f}**" if s["tg_steady_mean"] is not None else "—"
            ttft = f"{s['notes_ttft']:.3f}" if s["notes_ttft"] is not None else "—"
            vram = str(s["min_free_mib"]) if s["min_free_mib"] is not None else "—"
            lp = f"{s['link_pinned']:.2f}" if s["link_pinned"] is not None else "—"
            le = f"{s['link_engine']:.1f}" if s["link_engine"] is not None else "—"
            if s["hash_total"]:
                hashes = (
                    f"baseline ({s['hash_matched']}/{s['hash_total']})"
                    if s["is_baseline"]
                    else f"{s['hash_matched']}/{s['hash_total']}"
                )
            else:
                hashes = "—"
            chk = "pass" if s["checks_ok"] else "FAIL"
            lines.append(f"| `{s['tag']}` | {slots} | {tg} | {ttft} | {vram} | {lp} / {le} | {hashes} | {chk} |")
    else:
        lines.append("| Arm | Key resource (slots / VRAM / RAM) | Steady decode (tok/s) | Prefill / TTFT | Quality / Parity | Notes |")
        lines.append("|---|---|---:|---|---|---|")
        lines.append("| `before` (live control) | TODO: fill | TODO: fill | TODO: fill | baseline | — |")
        lines.append("| `candidate` | TODO: fill | TODO: fill | TODO: fill | TODO: fill | — |")
        lines.append("| `after` (live control) | TODO: fill | TODO: fill | TODO: fill | TODO: fill | — |")
    lines.append("")
    lines.append("## 3. Mechanism (Why)")
    lines.append("")
    lines.append("TODO: Explain the physical mechanism behind the measured gain, loss, or neutrality (slots, PCIe traffic, host RAM, kernel bottleneck, or quality delta).")
    lines.append("")
    lines.append("## 4. Verdict & Revisit Condition")
    lines.append("")
    lines.append("- **Verdict:** TODO: `Promoted` / `Opt-in on develop` / `Not carried` / `Rejected`")
    lines.append("- **Revisit only if:** TODO: State the exact workload, context length, quant, or upstream change that would justify re-running.")
    lines.append("")
    lines.append("## 5. Serving Impact & Links")
    lines.append("")
    lines.append("- **Serving impact:** TODO: `Serving unchanged.` or exact rollback steps.")
    if model and model in MODEL_PAGES:
        lines.append(f"- **Model living page:** [`{MODEL_PAGES[model]}`](../../../{MODEL_PAGES[model]})")
    if adastrata:
        lines.append("- **Fork ledger:** `vendor/adastrata-integration/docs/ADA_FIXES.md`")
    lines.append("")
    return "\n".join(lines)


def cmd_init(args: argparse.Namespace) -> int:
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    readme_path = out_dir / "README.md"
    if readme_path.exists() and not args.force:
        print(f"Refusing to overwrite existing {readme_path} (pass --force to replace).", file=sys.stderr)
        return 2

    arm_summaries: list[dict[str, object]] = []
    hw_summary = "TODO: capture via bench-models/bench-env.sh --frontmatter"

    if args.source_dir:
        src = Path(args.source_dir).resolve()
        if not src.is_dir():
            print(f"Source directory not found: {src}", file=sys.stderr)
            return 2
        arm_summaries = parse_compare_ada_run(src)

        # Copy structured evidence files into out_dir (skip huge raw engine/router logs)
        arms_jsonl = src / "arms.jsonl"
        if arms_jsonl.is_file():
            shutil.copy2(arms_jsonl, out_dir / "arms.jsonl")
        elif (src / "run.log").is_file() and arm_summaries:
            json_lines = [
                ln
                for ln in (src / "run.log").read_text(encoding="utf-8", errors="replace").splitlines()
                if ln.startswith("{")
            ]
            (out_dir / "arms.jsonl").write_text("\n".join(json_lines) + "\n", encoding="utf-8")

        if arm_summaries:
            (out_dir / "summary.jsonl").write_text(
                "\n".join(json.dumps(s) for s in arm_summaries) + "\n",
                encoding="utf-8",
            )
            for s in arm_summaries:
                arm_env = src / "arms" / str(s["tag"]) / "bench.env"
                if arm_env.is_file():
                    short_name = str(s["tag"]).split("-")[-1]
                    dst_env = out_dir / f"{short_name}.env"
                    shutil.copy2(arm_env, dst_env)
                    if hw_summary.startswith("TODO:"):
                        hw_summary = _extract_env_summary(dst_env)
        else:
            # Generic run: copy *.env and compact *.jsonl if present
            for env_f in sorted(src.glob("*.env")):
                shutil.copy2(env_f, out_dir / env_f.name)
                if hw_summary.startswith("TODO:"):
                    hw_summary = _extract_env_summary(env_f)
            for jl in sorted(src.glob("*.jsonl")):
                shutil.copy2(jl, out_dir / jl.name)
            if not list(out_dir.glob("*.jsonl")) and not list(out_dir.glob("*.env")) and (src / "run.log").is_file():
                shutil.copy2(src / "run.log", out_dir / "run.log")

    content = render_report(
        title=args.title,
        model=args.model,
        source_rev=args.rev or "TODO: exact commit SHA",
        candidate_desc=args.candidate or "TODO: live control vs candidate binary/switch",
        hw_summary=hw_summary,
        arm_summaries=arm_summaries,
        adastrata=args.adastrata,
        tag=args.tag,
    )
    readme_path.write_text(content, encoding="utf-8")
    print(f"Wrote {readme_path} ({len(arm_summaries)} parsed arms)")
    return 0


def check_report(
    result_dir: Path,
    repo_root: Path = ROOT,
    model: str | None = None,
    adastrata: bool = False,
    tag: str | None = None,
) -> list[str]:
    errors: list[str] = []
    readme = result_dir / "README.md"
    if not readme.is_file():
        return [f"Missing {readme}"]

    text = readme.read_text(encoding="utf-8", errors="replace")

    # 1. Required sections
    for label, pattern in REQUIRED_SECTION_PATTERNS:
        if not pattern.search(text):
            errors.append(f"README.md missing required section: {label}")

    # 2. No leftover TODO placeholders
    todo_lines = [i + 1 for i, ln in enumerate(text.splitlines()) if "TODO:" in ln]
    if todo_lines:
        errors.append(f"README.md still has TODO placeholders on line(s): {', '.join(map(str, todo_lines))}")

    # 3. At least one raw evidence artifact beside README.md
    evidence = [
        p.name
        for p in result_dir.iterdir()
        if p.is_file() and p.name != "README.md" and p.suffix.lower() in EVIDENCE_SUFFIXES
    ]
    if not evidence:
        errors.append(
            f"No raw evidence file ({', '.join(EVIDENCE_SUFFIXES)}) found in {result_dir}"
        )

    dir_name = result_dir.name

    # 4. Model living page cross-link
    if model:
        page_rel = MODEL_PAGES.get(model)
        if not page_rel:
            errors.append(f"Unknown --model {model!r} (expected one of {', '.join(sorted(MODEL_PAGES))})")
        else:
            page_path = repo_root / page_rel
            if not page_path.is_file():
                errors.append(f"Model living page not found: {page_path}")
            elif dir_name not in page_path.read_text(encoding="utf-8", errors="replace"):
                errors.append(f"Model living page {page_rel} does not reference {dir_name}")

    # 5. adastrata ADA_FIXES.md cross-link
    if adastrata:
        ada_fixes = repo_root / ADA_FIXES_REL
        if not ada_fixes.is_file():
            errors.append(f"Fork fix inventory not found: {ada_fixes}")
        else:
            fixes_text = ada_fixes.read_text(encoding="utf-8", errors="replace")
            if dir_name not in fixes_text and (not tag or tag not in fixes_text):
                errors.append(
                    f"{ADA_FIXES_REL} does not reference {dir_name}"
                    + (f" or {tag}" if tag else "")
                )

    return errors


def cmd_check(args: argparse.Namespace) -> int:
    result_dir = Path(args.result_dir).resolve()
    if not result_dir.is_dir():
        print(f"Result directory not found: {result_dir}", file=sys.stderr)
        return 2

    errors = check_report(
        result_dir,
        repo_root=Path(args.repo_root).resolve(),
        model=args.model,
        adastrata=args.adastrata,
        tag=args.tag,
    )
    if errors:
        print(f"FAIL {result_dir.name}:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1
    print(f"PASS {result_dir.name}: 5-part README, evidence artifacts, and cross-links verified")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Scaffold a 5-part README.md and copy clean evidence")
    p_init.add_argument("out_dir", help="Destination directory (e.g. logs/results/<exp>-<YYYYMMDD>)")
    p_init.add_argument("--title", required=True, help="Report title")
    p_init.add_argument("--model", choices=sorted(MODEL_PAGES), help="Model family for living-page link")
    p_init.add_argument("--source-dir", help="Scratch run directory containing run.log / arms.jsonl / *.env")
    p_init.add_argument("--rev", help="Exact commit SHA tested")
    p_init.add_argument("--tag", help="Git archive/candidate tag (e.g. cand/2026-12-29/<name>)")
    p_init.add_argument("--candidate", help="Short baseline vs candidate summary")
    p_init.add_argument("--adastrata", action="store_true", help="Include ADA_FIXES.md fork ledger pointer")
    p_init.add_argument("--force", action="store_true", help="Overwrite existing README.md")
    p_init.set_defaults(func=cmd_init)

    p_check = sub.add_parser("check", help="Validate 5-part README, evidence files, and 3-place links")
    p_check.add_argument("result_dir", help="Directory under logs/results/<exp>-<YYYYMMDD>")
    p_check.add_argument("--model", choices=sorted(MODEL_PAGES), help="Verify link in docs/<model>-internal.md")
    p_check.add_argument("--adastrata", action="store_true", help="Verify reference in ADA_FIXES.md")
    p_check.add_argument("--tag", help="Alternative tag identifier to accept in ADA_FIXES.md")
    p_check.add_argument("--repo-root", default=str(ROOT), help="L3MS repo root (default: auto)")
    p_check.set_defaults(func=cmd_check)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
