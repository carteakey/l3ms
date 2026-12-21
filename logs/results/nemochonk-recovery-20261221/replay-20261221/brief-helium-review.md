> Sanitized archive of `.local/nemochonk-recovery/replay-20261221/brief-helium-review.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Task: Independent Pre-Publish Review of NemoChonk 95B Blog Post

You are a fresh Helium reviewer (`--role reviewer --model gemini-helium-high`) in `<BLOG_REPO>`.

## Scope
Review `<BLOG_REPO>/src/posts/local-inference/2026-12-18-nemochonk-95b-on-an-rtx-4070.md` before final git commit and push to publish.

## Checks to Run
1. **Factual verification** against primary sources:
   - `<L3MS_ROOT>/.local/nemochonk-recovery/replay-20261221/TAKEOVER-REPORT.md`
   - `<L3MS_ROOT>/logs/results/nemochonk-kld-20261221-chonk-tinyk/README.md`
   - Verify every single number, percentage, URL, date, and claim in the updated sections.
2. **Voice & style verification** against `<BLOG_REPO>/.agents/skills/human-writer/SKILL.md` and `dataviz/SKILL.md`:
   - Zero em dashes (`—`).
   - Natural first-person voice, contractions, zero AI hype/filler/recap headings.
   - Frontmatter valid for publication (`hidden` removed, `updated: 2026-12-21`, `description <= 120 chars`, valid `sources` YAML).
   - New `{% progression_chart %}` follows `dataviz/SKILL.md` (single highlight, valid syntax, truthful caption).
3. **Full site build & checks:**
   - Run `npm run check:content && npm run check:design && npm run build` in `<BLOG_REPO>` and confirm the built HTML page `_site/blog/local-inference/nemochonk-95b-on-an-rtx-4070/index.html` (or wherever Eleventy outputs it) exists, is NOT hidden/draft, and renders all 3 SVG charts cleanly with zero errors.
4. **Read-only review:** Do NOT edit files, do NOT commit or push.
5. Write your concise verdict (PASS or FIX with specific line-level findings) to `<L3MS_ROOT>/.local/nemochonk-recovery/replay-20261221/worker-review-report.md` and run `orcherd done --result-file <L3MS_ROOT>/.local/nemochonk-recovery/replay-20261221/worker-review-report.md`, then end your turn.
