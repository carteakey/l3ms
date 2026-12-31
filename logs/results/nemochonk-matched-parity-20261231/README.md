# NemoChonk 95B Matched Parity Shootout (2026-12-31)

## 1. Pin & Setup

- **Engines & Revisions:**
  - **Basalt-Ada `v0.12.0-ada.2`** (`vendor/basalt-ada/basalt-v0.12.0-ada.2-linux-x64/bin/basalt`, `--kv int8` and default `--kv fp8`, `kv-resident=host`, `resident-budget-gib=47`, text-only)
  - **NimbleChonk `pr-all` (`0abacb9`)** (`vendor/nimblechonk-prs/build/nimblechonk`, `--gdp-nvfp4 off`, `--vision-mode auto`, tested with `--no-disk-spillover` and with `--disk-spillover on --disk-cache-dir /dev/shm/nimble-kv --disk-cache-max-gb 4.0`)
  - **Strata `ncx` `90a1ee765`** (`vendor/adastrata-releases/61b8529a.../strata-nemochonk`, live `GSQ-RCO-IQ3_S`, DMTP-5, `--conversation-cache-ckpts 3`, GPU-borrowed vision)
- **Hardware & Power State:** RTX 4070 12 GB (`sm_89`), i5-12600K (`avx_vnni`, no AVX-512), 64 GB DDR5-5200, Linux (`performance` governor, `llama-swap` stopped via `maintenance/gpu-slot.sh run --router-down`).
- **Artifacts:** [`summary.json`](summary.json), [`nimble-shm-kv.json`](nimble-shm-kv.json), [`runs.jsonl`](runs.jsonl).

## 2. Measured Results

### Matched 4-Prompt Decode (`max_tokens=512`, cold prompts) & 16K Chat Switch

Every arm ran the exact same 4 cold prompts (`arch`, `rust`, `pybug`, `json`) at **greedy (`temperature=0.0`)** and **daily sampled (`temperature=1.0, top_p=1.0`)**, followed by a **16K alternating chat switch** (`Chat A ~15.8K` -> `Chat B ~16.1K` -> switch back to `Chat A` turn 2).

| Engine / Arm | SSD Spill | Free RAM (loaded) | Greedy Mean (`T=0`) | Sampled Mean (`T=1.0`) | 16K Cold TTFT | 16K Switchback TTFT (Speedup) |
|---|---|---:|---:|---:|---:|---:|
| **Basalt-Ada `fp8 + hostkv`** *(default KV, text)* | **`0 GiB`** | `5.8 GiB` | **`110.74 t/s`** | **`108.84 t/s`** | `6.45 s` (`2,458` pp) | **`0.226 s`** (**28.5×**) |
| **NimbleChonk `pr-all`** *(live, MXFP8 GDP, vision)* | **`0 GiB`** | **`16.9 GiB`** | **`101.64 t/s`** | **`104.19 t/s`** | `9.35–9.80 s` (`1,616–1,694` pp) | **`0.425 s`** (**22.0×**, `/dev/shm` tmpfs) / `8.51 s` (`--no-disk-spillover`) |
| **Basalt-Ada `int8 + hostkv`** *(0.9 GiB spill)* | `0.9 GiB` (`290` exp) | `6.3 GiB` | `87.68 t/s` | `85.95 t/s` | `6.40 s` (`2,477` pp) | **`0.264 s`** (**24.2×**) |
| **Strata `ncx` `90a1ee765`** *(live `IQ3_S`, vision)* | **`0 GiB`** | **`16.2 GiB`** | `79.35 t/s` | `74.28 t/s` | `7.51 s` (`2,110` pp) | **`0.285 s`** (**26.4×**) |

All 4 arms answered `KESTREL-419` (Chat A) and `FALCON-882` (Chat B) accurately on both turns.

### Basalt-Ada `--kv fp8` 120K 8-City Vault Recall

| Arm | Prompt Tokens | Prefill (TTFT) | Decode (client / engine) | Recall |
|---|---:|---:|---:|---|
| `basalt_fp8_hostkv` (`rb47`, `0` SSD) | `120,206` | **`2,578 t/s`** (`46.64 s`) | **`96.82`** / `97.4 t/s` (`632` tok) | **8/8 PASS** |

## 3. Mechanism (Why)

1. **Matched daily-sampled decode gap between Basalt-Ada and NimbleChonk is only 4.3%:** On identical 512-token prompts, NimbleChonk hits **`104.2 t/s`** vs Basalt-Ada's **`108.8 t/s`** (`101.6` vs `110.7` greedy), while keeping vision enabled, 3.1× lower KLD (`0.0077` vs `0.0240`), and `16.9 GiB` RAM free.
2. **NimbleChonk multi-chat switching fixed with `/dev/shm` (`nimble-shm-kv.json`):** With `--no-disk-spillover`, switching back to Chat A evicted it (`8.51 s` re-ingest). Pointing `--disk-spillover on --disk-cache-dir /dev/shm/nimble-kv --disk-cache-max-gb 4.0` at tmpfs RAM restores `16,125/16,147` tokens in **47 ms** (`0.425 s` TTFT, **22.0× speedup**, `110 MiB` per 16K chat, `~0.45 MB` block-device writes = zero SSD wear). Note one quirk caught in `radix_cache.cpp:1228`: `nvme-msg-continue` only writes `conv.bin` when a turn hits EOS (`finish_reason: "stop"`); turns truncated by `max_tokens` fall back to cold re-ingest.
3. **Basalt-Ada's 64 GB RAM cliff is razor-sharp:** Just **`0.9 GiB`** (`290` of `14,336` experts = `2%`) spilling onto SSD when starting at `54.5 GiB` available RAM dropped Basalt-Ada from **`110.7 -> 87.7 t/s`** (`-21%`), falling behind NimbleChonk.
4. **Strata `ncx` DMTP-5 drops `-6.4%` under `T=1.0` sampling** (`79.35 -> 74.28 t/s`), while Basalt-Ada (`-1.7%`) and NimbleChonk (`+2.5%`, within noise) hold full speed.

## 4. Verdict & Revisit Condition

- **Verdict:** `Promoted` — promote `nemochonk-95b-a7b-nimble` (with `/dev/shm/nimble-kv` tmpfs spillover) as the default `nemochonk` and `local/mistral-5-0-nano` alias; keep `nemochonk-95b-a7b-iq3s-vision` (`90a1ee765`) as the fast-swap 3-bit fallback; do not serve Basalt-Ada (`0.0240` KLD > `0.013` gate and 64 GB RAM cliff).
- **Revisit only if:** Basalt-Ada cuts full-vocab KLD below `0.013` and fits 0-SSD with vision on 64 GB RAM, or upstream NimbleChonk merges PRs #11–#13 and adds pre-EOS checkpointing for truncated turns.

## 5. Serving Impact & Links

- **Serving impact:** `llama-swap.yaml` moves aliases `nemochonk` and `local/mistral-5-0-nano` onto `nemochonk-95b-a7b-nimble` and switches `--no-disk-spillover` to `--disk-spillover on --disk-cache-dir /dev/shm/nimble-kv --disk-cache-max-gb 4.0`. Rollback: move both aliases back to `nemochonk-95b-a7b-iq3s-vision` and run `~/services/l3ms/deploy-from-repo.sh`.
- **Model living page:** [`docs/nemochonk-95b-a7b-internal.md`](../../../docs/nemochonk-95b-a7b-internal.md)
