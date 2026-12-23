# Strata & PolyStrata Serving Config Mirrors

Git-tracked canonical mirrors of the active Strata and PolyStrata JSON serving configs referenced by `llama-swap.yaml`.

Because `vendor/` is gitignored, `maintenance/profile_resolver.py` and `src/profile_contract.rs` read the live `vendor/` JSON on the serving host and fall back to `maintenance/configs/strata/<filename>` when `vendor/` is absent (such as GitHub Actions CI). This lets local hosts and CI compute identical resolved profile signatures and regenerate `docs/generated-models.js` byte-for-byte.

`python3 maintenance/check-serving-configs.py --local-paths` compares every live referenced `vendor/` JSON against its mirror here and fails on live-vs-mirror drift or a missing mirror.

---

## Active Mirrors (9)

| Mirror File | Source Vendor Tree | Served Profile ID | Role / Key Settings |
| :--- | :--- | :--- | :--- |
| `strata-qwen4-35b-a3b-iq3xxs-df2-k8v4.json` | `vendor/strata-q4-next/` | `qwen4-35b-a3b` | Primary preload: GSQ-RCO-IQ3_XXS + Q8_0 PLE + DFlash 2 (`--spec 6 --draft-conf 0.35`), 256k `k8v4` `--kv-grow`, engine `0.1.89` defaults |
| `strata-qwen4-35b-a3b.json` | `vendor/strata-q4/` | `qwen4-35b-a3b-q4` | Unlisted Q4 fallback: UD-Q4_K_XL + Q8_0 PLE + MTP (`--spec 4`), 256k `k8v4` `--kv-grow` |
| `strata-qwen4-35b-a3b-vision.json` | `vendor/strata-q4/` | `qwen4-35b-a3b-vision` | Multimodal Qwen4-35B-A3B UD-Q4_K_XL + BF16 `mmproj` (CPU `strata-vision`) |
| `strata-qwen4-35b-a3b-loop.json` | `vendor/strata-q4/` | `qwen4-35b-a3b-loop` | Unlisted 2-pass Loop adapter + MTP (`--spec 3`) |
| `strata-ud-iq2_xs-ple_q8.json` | `vendor/polystrata-lean/` | `qwen38-flash-next-plat` | Deep reasoning 180B MoE: UD-IQ2_XS + Q8_0 PLE + MTP (`--spec 4`), 128k `k8v4` `--kv-grow`, `STRATA_HC_Q8=1`, `STRATA_ADAPT_FETCH=1` |
| `strata-vision-ple_q8.json` | `vendor/polystrata-lean/` | `qwen38-flash-next-plat-vision` | Multimodal Qwen3.8-Flash-Next UD-IQ2_XS + CPU `strata-vision` (`mmproj-F16`) |
| `strata-sc117-iq3_xxs-ple_q8.json` | `vendor/polystrata-lean/` | `qwen38-flash-next-plat-abliterated` | Uncensored SC117 GSQ-RCO IQ3_XXS + Q8_0 PLE, 128k `k8v4` |
| `strata-sc117-vision-ple_q8.json` | `vendor/polystrata-lean/` | `qwen38-flash-next-plat-abliterated-vision` | Uncensored SC117 + CPU `strata-vision` (`mmproj-F16`) |
| `polystrata-inkling2-iq3s-256k.json` | `vendor/polystrata-lean/` | `inkling-2-mini` | Inkling 2 Mini GSQ-RCO IQ3_S + DFlash 2 Q8_0 + CPU `strata-vision`, 256k elastic FP8 (`--vram-pool --loop-bf16`) |

> **Legacy unreferenced configs:** `strata-iq3_xxs.json`, `strata-iq3_xxs-ple_q8.json`, `strata-sc117-iq3_xxs.json`, and `strata-vision.json` are historical `vendor/strata-lean/` snapshots not referenced by any active profile in `llama-swap.yaml`.

---

## Per-Tree Sync & Verification

Always copy each JSON only between this directory and its owning vendor tree (never `cp *.json` into `vendor/strata-lean/`):

### Promote live vendor edits into tracked mirrors

```bash
cp vendor/strata-q4-next/strata-qwen4-35b-a3b-iq3xxs-df2-k8v4.json maintenance/configs/strata/
cp vendor/strata-q4/strata-qwen4-35b-a3b{,-vision,-loop}.json maintenance/configs/strata/
cp vendor/polystrata-lean/{strata-ud-iq2_xs-ple_q8,strata-vision-ple_q8,strata-sc117-iq3_xxs-ple_q8,strata-sc117-vision-ple_q8,polystrata-inkling2-iq3s-256k}.json maintenance/configs/strata/
```

### Restore tracked mirrors onto a fresh host

```bash
cp maintenance/configs/strata/strata-qwen4-35b-a3b-iq3xxs-df2-k8v4.json vendor/strata-q4-next/
cp maintenance/configs/strata/strata-qwen4-35b-a3b{,-vision,-loop}.json vendor/strata-q4/
cp maintenance/configs/strata/{strata-ud-iq2_xs-ple_q8,strata-vision-ple_q8,strata-sc117-iq3_xxs-ple_q8,strata-sc117-vision-ple_q8,polystrata-inkling2-iq3s-256k}.json vendor/polystrata-lean/
```

### Verify mirror parity and profile signatures

After syncing any active mirror, reconcile `docs/dashboard-meta.json` (`profileSignature`), regenerate `docs/generated-models.js`, and verify:

```bash
python3 maintenance/check-serving-configs.py --local-paths
python3 docs/generate_dashboard_data.py --check
```
