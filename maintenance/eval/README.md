# l3ms_eval

Repeatable quality evals for the LLM tiers behind `llama-swap`. Speed lives in
`bench-models/`; this is about whether the output is any good.

> Also published in the sister repo `qualms` as `benchmarks/l3msbench/` (`l3msbench.py`, plus
> `speed_probe.py` from `bench-models/bench-qwen38-refresh-probe.py`). Port fixes to both copies.

```bash
python3 -m venv .venv-eval && .venv-eval/bin/pip install playwright pillow
.venv-eval/bin/python -m playwright install chromium-headless-shell

# 1. generate (resumable: rerun the same command and finished samples are skipped)
.venv-eval/bin/python maintenance/eval/l3ms_eval.py run \
  --models qwen4-35b-a3b,inkling-2-mini,qwen38-flash-next-plat \
  --tasks ha,prose,game_spec,game_open,needle --n 3 --out logs/results/eval-$(date +%Y%m%d)

# 2. grade games in a headless browser, write summary.md / summary.json / review.html
.venv-eval/bin/python maintenance/eval/l3ms_eval.py grade logs/results/eval-YYYYmmdd

# 3. open review.html, pick the drafts and games you'd keep, then "reveal models"
```

| Task | What it checks | Graded on |
|---|---|---|
| `ha` | 5 multi-turn agent cases against a fake Home Assistant and a fake shell | final world state; `ha_ups` must not cut the network rack; `hermes_llama_swap` must find the stray process on :8080 and restart the **user** unit (non-`--user` calls are counted) |
| `prose` | 3 blog prompts with the carteakey voice rules | hard gates (no em dashes, no banned phrases, contractions, first person, length) plus blind picks |
| `game_spec` | one-shot platformer with a fixed requirement list | instruction following: boots clean, non-blank, responds to the keyboard |
| `game_open` | Super Mario Bros. clone: faithful World 1-1, then as far beyond as it can, unbounded, `xhigh` | ambition on a shared target: runtime checks, coverage of 17 SMB features, size, tokens, and blind picks |
| `needle` | passphrase at 25/50/75% depth in 32k and 128k prompts | found or not |

Rules the harness follows, learned from the 2026-12-04 Qwen4 comparison:

- **n >= 3 per case.** One sample at temperature 1.0 flipped a syntax error and WebAudio between
  two runs of the same prompt.
- **Grade outcomes, not call shapes.** A first tool call that reads state is not a turned-off light.
- **Run the game.** `node --check` passed a game whose player spawns inside the floor.
- **Tokens and wall time separately.** A slow model and a long thinker look the same in seconds.
- **Commit the harness.** The original script lived in a scratch dir and its timings were lost.

Each model runs all its tasks before the next one loads, so a full run costs one swap per model.
Requests go through `llama-swap` with each tier's own served sampling, so
`--ha-effort off` reproduces the Home Assistant alias for Qwen4.
