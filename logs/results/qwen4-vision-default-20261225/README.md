# Qwen4 35B-A3B: the daily profile with a picture reader (2026-12-25)

Same weights, engine 0.1.89 and flags, plus `--vision` and `mmproj-BF16.gguf` from Unsloth, encoder on the CPU. Order text, vision, text, vision (`run.sh`). A CPU render ran beside it.

| t/s | Text only | With pictures |
|---|---:|---:|
| Write 900 tokens, temperature 1 | 157, 194 | 215, 203 |
| Read 17K to 20K | 3,268 to 3,885 | 3,775 to 3,889 |
| Read 125K | 3,583, 3,559 | 3,573, 3,583 |
| Free RAM when loaded | 40,561, 40,296 MiB | 39,563, 39,717 MiB |

- The speed differences are noise. Lowest free VRAM is 578 MiB in all four runs.
- Pictures 9 of 9 (one full set). Home Assistant tool call and other tool calls pass in all four runs.
- Recall 8/8 in three runs. One vision run refused to list the "access codes" (0/8); it is a refusal, not lost context.
- No KLD run: weights, engine and text flags are unchanged.
