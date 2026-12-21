> Sanitized archive of `.local/nemochonk-recovery/next-20261219/wave2-receipts/cleanup-incident.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Terminal cleanup incident and recovery

## Incorrect release

At 2026-12-19 22:46:37 UTC, the supervisor released `disp-022` while believing it belonged to `nemostrata`.

The receipt proved that it belonged to `nemoquant`, task `task-004`, terminal `t13h`. That terminal also hosted the active Wave 2 dispatch `disp-003`.

The audit-order inference was wrong. No `bench/` output directory existed, so no partial benchmark deliverable was lost.

Receipt: `nemostrata.release.json`. The filename records the intended target, not the actual receipt owner.

## Recovery

1. Confirmed that `task-025` remained `in_progress` and that no resume session ID was recorded.
2. Started a fresh session for the same task at 22:47:17 UTC. New dispatch: `disp-013`. New terminal: `t15s`.
3. Attached `nemoquant-recovery-brief.md`, which points to the original benchmark brief.
4. Stopped only the old dead dispatch `disp-003` at 22:47:33 UTC.
5. Queried `store.sqlite3` in read-only mode and confirmed that `disp-005` belonged to `nemostrata`, task `task-009`, terminal `t13j`.
6. Released that confirmed dispatch at 22:47:53 UTC. Receipt: `nemostrata.release-correct.json`.

## Additional finding

Both approved Wave 2 seats were still paused with unread dispatches. Neither output directory existed. The supervisor resumed `nemoquant` and `nemokldwire` at 22:48:27 UTC under the existing Wave 2 approval.

Receipts: `nemoquant.resume.json` and `nemokldwire.resume.json`.

## Prevention

- Verify dispatch ownership in `store.sqlite3` before every release.
- Never infer ownership from audit ordering.
- Check `seat_id`, `task_id`, and `terminal_address` in every release receipt before the next mutation.
- Explicitly verify that approved seats are unpaused after dispatch.
