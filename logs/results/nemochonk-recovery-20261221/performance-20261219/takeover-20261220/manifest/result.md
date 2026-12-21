> Sanitized archive of `.local/nemochonk-recovery/performance-20261219/takeover-20261220/manifest/result.md`. The original is preserved locally. Operational IDs and host paths are redacted. Local-only evidence links are plain text.

# Wave 10 offline command manifest

Completed dispatch `disp-025` on `main` at `dec3d57d8263395efc909723d853f8ea65045c7f`. No commit. `git --no-optional-locks diff --stat -- .` in this ignored output directory was empty. The existing worktree diff was outside this directory.

- `manifest.py` prints inspection-only JSON for ref_start, matched_pre, direct, matched_post and ref_end. All use pp2048, tg1, ctx2176 and ten repeats. Only direct adds `NC_PREFILL_DIRECT_PIN=1` to the matched environment. There is no inherited environment or execution mode.
- `preview.json` contains the default plan. Optional `--run-id NAME` selects an unused child of this directory. Each arm gets a distinct planned profile path. Existing roots and symlinks are rejected. No files are staged.
- `check_preflight(plan, arm_name, evidence)` raises ValueError on incomplete or inconsistent offline evidence. `test_manifest.py` includes example synthetic evidence. Candidate SHA comes from evidence at preflight. The CLI always reports preflight as unverified.

## CPU verification

From `.local/nemochonk-recovery/performance-20261219/takeover-20261220/manifest/` the following passed.

```sh
python3 -B -m unittest -v test_manifest
python3 -B manifest.py > preview.json
python3 -B manifest.py | cmp - preview.json
```

Five tests passed, zero failed. Regeneration matched byte for byte.

## Limits

No builds, engine or model execution, GPU access, service operations, edits to pre-existing files, Git changes or dispatches. Live evidence remains unverified. An eventual supervisor must independently verify the gates, create fresh private copies exclusively, check hashes, monitor RAM and reject clamping. This output grants no execution approval and makes no performance claim.
