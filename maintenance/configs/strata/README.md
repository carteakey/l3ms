# Strata & PolyStrata Serving Config Mirrors

Git-tracked canonical mirrors of the active Strata and PolyStrata JSON serving configs referenced by `llama-swap.yaml`.

Because `vendor/` is gitignored, `maintenance/profile_resolver.py` and `src/profile_contract.rs` read the live `vendor/` JSON on the serving host and fall back to `maintenance/configs/strata/<filename>` when `vendor/` is absent (such as GitHub Actions CI). This lets local hosts and CI compute identical resolved profile signatures and regenerate `docs/generated-models.js` byte-for-byte.

`python3 maintenance/check-serving-configs.py --local-paths` compares every live referenced `vendor/` JSON against its mirror here and fails on live-vs-mirror drift or a missing mirror.

---

## Active Mirrors (5)

| Mirror File | Source Vendor Tree | Served Profile ID | Role / Key Settings |
| :--- | :--- | :--- | :--- |
| `strata-qwen4-35b-a3b-iq3xxs-df2-k8v4.json` | `vendor/strata-q4-next/` | `qwen4-35b-a3b` | Primary preload: GSQ-RCO-IQ3_XXS + Q8_0 PLE + DFlash 2 (`--spec 6 --draft-conf 0.35`), 256k `k8v4` `--kv-grow`, engine `0.1.89` defaults |
| `strata-qwen4-35b-a3b-iq3xxs-df2-k8v4-vision.json` | `vendor/strata-q4-next/` | `qwen4-35b-a3b` | **Live since 2026-12-25**: the same plus pictures, on engine and Control `0.1.97` since 2026-12-29. The row above is the older text-only setup on `0.1.89`; to use it, also set the Control paths in `llama-swap.yaml` back to `0.1.90` |
| `strata-nemochonk-iq3s.json` | `vendor/strata-ncx-patched/` | `nemochonk-95b-a7b-iq3s` | NemoChonk 95B GSQ-RCO IQ3_S + DMTP-5 on `ncx`, 128k `q8_0`, `NCX_SPEC_CPU=0`, 3 GiB conversation cache |
| `strata-nemochonk-iq3s-vision.json` | `vendor/strata-ncx-vision/` | `nemochonk-95b-a7b-iq3s-vision` | The same, plus the vision encoder in RAM |
| `strata-ud-iq2_xs-ple_q8.json` | `vendor/polystrata-lean/` | `qwen38-flash-next-plat` | Deep reasoning 180B MoE: UD-IQ2_XS + Q8_0 PLE + MTP (`--spec 4`), 128k `k8v4` `--kv-grow`, `STRATA_HC_Q8=1`, `STRATA_ADAPT_FETCH=1` |
| `strata-vision-ple_q8.json` | `vendor/polystrata-lean/` | `qwen38-flash-next-plat-vision` | Multimodal Qwen3.8-Flash-Next UD-IQ2_XS + CPU `strata-vision` (`mmproj-F16`) |
| `polystrata-inkling2-iq3s-256k.json` | `vendor/polystrata-lean/` | `inkling-2-mini` | Inkling 2 Mini GSQ-RCO IQ3_S + DFlash 2 Q8_0 + CPU `strata-vision`, 256k elastic FP8 (`--vram-pool --loop-bf16`) |

> **Legacy unreferenced configs:** `strata-iq3_xxs.json`, `strata-iq3_xxs-ple_q8.json`, and `strata-vision.json` are historical `vendor/strata-lean/` snapshots not referenced by any active profile in `llama-swap.yaml`.

---

## Per-Tree Sync & Verification

Always copy each JSON only between this directory and its owning vendor tree (never `cp *.json` into `vendor/strata-lean/`):

### Promote live vendor edits into tracked mirrors

```bash
cp vendor/strata-q4-next/strata-qwen4-35b-a3b-iq3xxs-df2-k8v4.json maintenance/configs/strata/
cp vendor/polystrata-lean/{strata-ud-iq2_xs-ple_q8,strata-vision-ple_q8,polystrata-inkling2-iq3s-256k}.json maintenance/configs/strata/
```

### Restore tracked mirrors onto a fresh host

```bash
cp maintenance/configs/strata/strata-qwen4-35b-a3b-iq3xxs-df2-k8v4.json vendor/strata-q4-next/
cp maintenance/configs/strata/{strata-ud-iq2_xs-ple_q8,strata-vision-ple_q8,polystrata-inkling2-iq3s-256k}.json vendor/polystrata-lean/
```

### Verify mirror parity and profile signatures

After syncing any active mirror, reconcile `docs/dashboard-meta.json` (`profileSignature`), regenerate `docs/generated-models.js`, and verify:

```bash
python3 maintenance/check-serving-configs.py --local-paths
python3 docs/generate_dashboard_data.py --check
```
