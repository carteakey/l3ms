# TUI review: design, queue, readings, chat and jobs (2026-12-23)

Review of `main` at `95dd649` against [the design language](tui-design-language.md) and
[workbench design](workbench-design.md), from the code and the committed
[screenshots](screenshots/README.md). Items marked **Fixed** were done on
`fix/tui-queue-and-readings`. The rest is a proposal and needs a yes first.

The look is good and stays. The problem is repetition: the same facts show up
two to four times, so nothing stands out.

## Against the vision

- **On track:** four views, one set of widgets, the Matrix look.
- **Drifted:** "numbers lead", but Overview grew from 8 tiles to 10. The Ops
  list is 14 scripts, where the vision was a few buttons.
- **Old review notes:** `app.rs` was flagged at 7,800 lines and is now 14,000.
  Move Jobs out of it as part of the Jobs work.

## Overview: one sentence and five tiles (tiles rejected)

**Decided 2026-12-23:** keep as many stats as possible on Overview. No tile is
removed or hidden; new stats are added beside the current ones. The sketch below
is kept as the record of what was turned down.

On one screen `? help` appears four times. VRAM, RAM, CPU, CPU temperature,
disk, governor and headless each appear twice.

```
 L3MS  1 Overview  2 Models  3 Chat  4 Jobs                      headless
 qwen4-35b-a3b is writing at 201 tok/s. GPU slot is free.      ﾊ  ﾄ  ｱ  ﾜ
 ────────────────────────────────────────────────────────────────────────
 Speed        Prefill       VRAM          RAM free       GPU
 201 tok/s    1449 tok/s    11.2/12 GB    7.3 GB         98% 61°C 142 W
 92% of bench reading 12k/32k 604 MB free 41 GB if unloaded
 ! /tmp is holding 2.1 GB of RAM    ! PCIe stuck at Gen1 while busy
 Recent requests ...
```

Numbers are made up. The sentence carries the character: the machine says what
it is doing, with the existing decode effect.

| | Metrics |
| --- | --- |
| Add | GPU slot holder and reason, speed against the model's own bench, RAM free if the model unloads, time until idle unload |
| Show only when wrong | PCIe, disk read, CPU, CPU temperature, governor, `/tmp`, swap, disks |
| Merge or move | GPU load, temperature and power into one tile; engine versions and KLD badges to Models |

## GPU queue

1. **Fixed.** Waiting looked like running. Jobs now shows `waiting` and who
   holds the slot, or how much RAM is missing, and `refused` instead of a plain
   failure. Any job that uses `require_heavy_slot` gets this.
2. **Fixed, differently.** The slot does not wait for a model that is answering,
   so a staged build could compile on all 16 threads beside it. It now runs at
   the lowest priority on 4 threads (`L3MS_BUILD_JOBS`). It keeps the shared slot:
   a separate lock would let a compile run during a bench and skew it.
3. **Fixed.** One waiting job blocked every other job. One read-only check can
   now run beside it.
4. **Fixed.** Retrying a job that changes something skipped the confirmation.
5. **Fixed.** Stop killed a job after 3 seconds, which could cut off a bench
   before it restarted the router. It now has 30 seconds.
6. **Fixed.** Quitting gave no warning while a job was running.

## Wrong readings

- **Fixed.** A 499 means the client hung up; it no longer counts as an error and
  the request list shows `Left`.
- **Fixed.** Disk read could follow the embedding server instead of the main
  model, mixed counters when the server changed, and called loading "expert spill".
- **Fixed.** `embeddinggemma-2` could be shown as the main model because it sorts
  first. Models in `exclusive: false` groups are now skipped.

## Key hints

**Decided 2026-12-23:** every shortcut is shown once, on the message line.

## Usage

**Decided 2026-12-23:** usage tiles on Overview, a fifth Usage view, and a
recorder timer.

## ASCII

**Decided 2026-12-23:** the logo is gone in ASCII mode; tile boxes stay.

The fallback works and the tiles are readable; the three-line logo is not. Drop
it there, since the `L3MS` badge is already in the top bar, and drop tile boxes.

## Chat

- **Fixed.** Most terminals send `Ctrl+M` as Enter, so the shown key for the
  model picker is now `Ctrl+T`.
- Proposed: merge the status, settings and conversation headings into one line
  and show key hints once.
- Proposed: context used against the limit, and a warning before a message swaps
  out the loaded model.

## Jobs to plug in (proposed)

Cut the 14 entries to five:

1. **Health check:** configs, bench drift, CPU, host and router in one result.
2. **Check engine updates:** the daily timer is written but not installed.
3. **Build staged engine:** build, smoke test on its own port, speed and quality
   check, then ask to promote (#41, #43).
4. **Free RAM:** preview, then confirm.
5. **Bench this model:** feeds the "% of bench" figure.

Keep promotion manual. The headless and desktop entries only print a command, so
they belong in Help.
