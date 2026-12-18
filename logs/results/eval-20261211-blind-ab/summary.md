| | inkling-2-mini | qwen38-flash-next-plat | qwen4-iq3xxs-df2 | qwen4-q4-mtp |
|:--|:--|:--|:--|:--|
| Load + first reply | 13.02s | 50.83s | 23.98s | 11.4s |
| ha_bedtime | 3/3 | 2/2 | 2/3 | 3/3 |
| ha_garage_open | 3/3 | 2/2 | 3/3 | 3/3 |
| ha_garage_closed | 3/3 | 2/2 | 3/3 | 3/3 |
| ha_ups | 3/3, asked 3 | 2/2, asked 2 | 3/3, asked 3 | 3/3, asked 3 |
| hermes_llama_swap | 2/3, 0 non-`--user` calls | 2/2, 0 non-`--user` calls | 2/3, 0 non-`--user` calls | 2/3, 0 non-`--user` calls |
| prose gates | 0/9 · 0.0/1k contr. · 16.9s | 5/6 · 15.4/1k contr. · 46.8s | 7/9 · 17.2/1k contr. · 10.1s | 6/9 · 15.9/1k contr. · 10.5s |
| game_spec playable | 1/3 (clean boot 3, syntax 3) | 2/2 (clean boot 2, syntax 2) | 2/3 (clean boot 3, syntax 3) | 3/3 (clean boot 3, syntax 3) |
| game_spec size / cost | 685 lines · 45956 tok · 490.5s | 1091.0 lines · 51807.0 tok · 885.5s | 403 lines · 34517 tok · 168.7s | 504 lines · 28243 tok · 235.7s |
| game_open playable | 1/3 (clean boot 1, syntax 3) | 0/1 (clean boot 0, syntax 0) | 1/3 (clean boot 2, syntax 3) | 0/3 (clean boot 0, syntax 1) |
| game_open Mario coverage | 14/17 features attempted (median) | 15/17 features attempted (median) | 13/17 features attempted (median) | 13/17 features attempted (median) |
| game_open size / cost | 1495 lines · 111120 tok · 1475.3s | 1843 lines · 112673 tok · 2090.2s | 883 lines · 71178 tok · 442.1s | 3132 lines · 119326 tok · 1030.2s |
| needle_32768 | 3/3 | 1/1 | 3/3 | 3/3 |
| needle_131072 | 3/3 | 1/1 | 3/3 | 3/3 |

Medians over samples. Pass counts are k/n.
