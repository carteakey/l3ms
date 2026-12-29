---
name: finish-change
description: >
  Closing checklist for any l3ms change that affects what is served or known: a new or changed model profile,
  quant, engine build, flag, alias or benchmark result. Use before saying such work is done, before committing
  it, and when asked to "update the docs", "update the site", "update the post" or "are the docs up to date".
---

# Finish a change

Go through every row. In your final message, report each one as **done**, **not needed** (why) or **waiting** (on whom).
Reading a page and finding it correct counts as done; assuming it is does not.

| # | Where | What |
|---|---|---|
| 1 | Live settings | `llama-swap.yaml` in the repo matches `~/services/l3ms/llama-swap.yaml` (`~/services/l3ms/deploy-from-repo.sh` copies it and restarts the router). Mirror engine JSON to `maintenance/configs/` |
| 2 | Model page `docs/<model>-internal.md` & dated report | Live table, Version History row, evidence link, what was rejected and why, rollback. For any benchmark/experiment under `logs/results/<exp>-<date>/`, pass `python3 maintenance/experiment-report.py check logs/results/<exp>-<date> --model <model> [--adastrata]`. **Search the page for statements the change made false** |
| 3 | `CHANGELOG.md` | One entry under Unreleased |
| 4 | Other docs | `AGENTS.md` tier row, `docs/engine-map.md`, `docs/engines-meta.json`, `docs/model-storage.md`, `docs/README.md` |
| 5 | Site l3ms.carteakey.dev | `docs/dashboard-meta.json`: the profile in `models` **and** in `mainModels` if people should find it. Then `python3 docs/generate_dashboard_data.py`. It is live only after a push |
| 6 | Clients | Pi `~/.pi/agent/models.json` and its copy in `agentk/configs/pi/`; Vibe `~/.vibe/config.toml` |
| 7 | Posts on carteakey.dev | Search `src/posts/local-inference/` and `src/notes/` for the model. List claims that are now wrong. Corrections and new posts follow `human-writer` there: no new draft without the author's own words |
| 8 | Engine patches | No commit or edit in `vendor/` that exists only on this PC: push it to our fork (`docs/engine-map.md`, "Where our engine patches live") |
| 9 | Checks | `python3 maintenance/check-serving-configs.py --local-paths`, `python3 -m unittest docs/test_generate_dashboard_data.py maintenance/test_serving_guardrails.py`, `node docs/test_dashboard.cjs`, and one real request through the router |
| 10 | Commit and push | Only your own files. Pushing publishes the site: ask unless the user already said to push |
| 11 | Worktrees & scratch | Remove any `~/repos/l3ms-wt/<name>` worktree and local branch created for this change once merged/archived (never touch another active agent's worktree); keep raw scratch dirs in `/tmp/` or `.local/`, never inside `logs/results/` |
