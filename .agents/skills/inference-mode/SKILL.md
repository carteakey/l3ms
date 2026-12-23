---
name: inference-mode
description: Free as much RAM as possible on this PC before a large model or a benchmark runs, by cleaning /tmp, closing desktop apps and optionally going headless. Use when asked for inference mode, turbo or full turbo, headless mode, more free RAM, or to close apps for a model, and before any NemoChonk speed test that is short of RAM.
---

# Inference mode

Large models here keep experts in RAM. When they no longer fit, they are read from disk on every pass. NemoChonk read a 40K chat at about
300 t/s with 5.7 GB free, and 650 to 800 with 8 GB or more. More RAM than the model needs does not make it faster.

For the full 28-layer NemoChonk load, the verified squeeze runbook (ledger, exact steps, 2026-12-23 numbers) is in
`docs/nemochonk-95b-a7b-internal.md` section 1, "Freeing RAM for the full 28-layer load".

Everything goes through `maintenance/inference-mode.py`. It changes nothing without `--yes`.

## Steps

1. **Look:** `maintenance/inference-mode.py status`. If it says "enough", tell the user and stop. For another model: `--need MIB`.
2. **Clean `/tmp`:** run `clean-tmp`, read the list, then `clean-tmp --yes`. `/tmp` is in RAM here. It deletes only what can be made again:
   Python environments, marked caches, CUDA compiler leftovers, and git clones with nothing unsaved. Anything in use or changed in the last 12 hours stays.
   For the folders it lists as not recognised, look inside and ask first.
3. **Close apps:** show the user the list from `status` and let them choose. Then `close NAME... --yes`. It asks the app to quit and never forces it.
   Do not close an app the user did not name. Programs in terminals (coding agents, dev servers) are listed for information only. Write down their session IDs before closing one.
4. **Headless, only when the user asks for it:** `headless --for 2h` prints a command for the user to run in their own terminal, because it needs their password.
   `--for` brings the desktop back by itself. Say first that every open window closes. Agent sessions, SSH and the models should keep running: they are
   not part of the desktop session. This has not been tried yet (2026-12-23), so save work first the first time.
5. **Check again:** `status`, then run the model through `maintenance/gpu-slot.sh`.
6. **Afterwards:** `desktop --yes`, or `sudo systemctl start display-manager`. Tell the user which apps were closed.

## RAM reclaim sources (this box, verified 2026-12-23)

Present these to the user and reclaim what they approve. The resident model is the biggest single item
(it returns to RAM when stopped, and `status` already counts it). Sizes are what each gave back on KPC.

| Source | RAM/swap back | How |
|---|---|---|
| Resident model (qwen4 etc.) | ~15 GiB | stops when NemoChonk is woken; `status` counts it |
| Stale zsh orphans (parent=systemd, CWD=/) | ~0.16 GiB swap + RAM | list `pgrep -x zsh` with parent+cwd; keep any whose parent is herdr-core/login or CWD is a project; SIGTERM, SIGKILL stragglers |
| Leftover duplicate daemons (e.g. old brew `herdr` tree) | ~0.1 GiB | SIGTERM the whole tree plus its child shells; `brew uninstall` does not kill running processes |
| Coding-agent daemon + bg-pty spares (`claude daemon run`) | ~0.2 GiB | SIGTERM the daemon; spares may ignore SIGTERM and need SIGKILL |
| Idle coding agents | 0.2-0.6 GiB each | `close NAME --yes`; record session IDs first; never a working agent |
| Stale /tmp folders (>12 h, unrecognised) | 0.2-0.5 GiB each | look inside, ask, then `rm -rf` |
| Orphaned agent session dirs (`/tmp/<agent>/s/*`) | 0.2-0.3 GiB each | confirm the owner process is gone (no open fds), then `rm -rf` |
| Optional daemons (expressvpn, tokemon) | 0.2-0.3 GiB | only if the user does not need them |

Never reclaim by: `swapoff` (freezes the PC), dropping page cache (already counts as available), or
deleting /tmp wholesale (open agent sessions use it).

## Do not

- Reset compressed swap (`swapoff`) to gain RAM: it unpacks everything into RAM and can freeze the PC.
- Drop the page cache. That memory already counts as available, and the model then has to read it from disk again.
- Delete `/tmp` as a whole. Running programs and open agent sessions use it.
- Turn on `CHONK_TURBO`. It was slower and failed recall.
- Change clocks or power limits here. `maintenance/cpu-power-state.sh check` covers the CPU state, and `status` shows it.
