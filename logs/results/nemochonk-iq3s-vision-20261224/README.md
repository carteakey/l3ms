# NemoChonk IQ3_S with images on Strata `ncx` (2026-12-24)

**Result: live as `nemochonk-95b-a7b-iq3s-vision`.** Same weights, drafting and 128K context as the daily, plus pictures.
Engine: `vendor/strata-ncx-vision`, branch `ncx-0242-vision` = the daily's engine + upstream PR 10758 (merged by hand onto v0.2.42) + PR 10932.

| Picture | Encode on the CPU | Encode with borrowed VRAM (PR 10758) |
|---|---:|---:|
| 1288x728 screenshot, 1,196 tokens | 58.6 s | **2.0 s** |
| 532x280, 190 tokens | 5.9 s | **0.7 to 1.3 s** |
| Same picture again | not tested | 0 s (kept in RAM) |

| Check | Result |
|---|---|
| Read text and colours, follow-up, two pictures, picture after 50K tokens | pass; same facts read as with the CPU encoder |
| Picture returned by a tool (PR 10932) | pass, only with the patched chat template |
| Tool call; long text answer after pictures | pass; 81 t/s |
| Writing on picture prompts | 70 to 82 t/s, drafting stays on |
| Text quality against MXFP4 | KLD 0.0421, same top token 92.79%: identical to the daily |
| Lowest free VRAM / free RAM while loaded | 119 MiB / 9 to 12 GiB; the encoder takes 1.75 GiB of RAM |
| Engine tests | 206 top-k cases, picture size test, 58 server tests: pass |

One run each. In the first run "text only" ran out of its 900 tokens while thinking; it passed with 6,000 (`run-tools.log`).

**Template:** the server reads the template from the tokenizer folder, so this profile has its own:
`/mnt/dev/models/strata-engine/NemoChonk-Nano-95B-A7B-Preview-Strata-vision/tokenizer` (links, plus the PR 10932 template).

`run.sh`, `run-tools.sh`, `probe.py`: the tests. `serve-cpu.json` turns borrowing off (`NCX_VISION_BORROW=0`). `strata-ncx-0242-vision.patch`: changes on top of the daily's engine.
