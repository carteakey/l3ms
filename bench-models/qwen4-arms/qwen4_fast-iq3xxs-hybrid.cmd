# qwen4_fast (chenwainuo/qwen4_fast, sm_89 build) on its IQ3_XXS 12 GB track: DFlash2 + 4-gram hybrid drafting,
# 64K INT8 KV, hot experts per its shipped profile. Weights on /mnt/media (see docs/qwen4-speed-ab-2026-12.md).
cd "$(dirname "$0")/../../vendor/qwen4_fast" || exit 1
exec taskset -c 0-11 .venv/bin/python tools/serve.py --host 127.0.0.1 --port "${PORT:-8031}" \
  --models-dir /mnt/media/models/chenwainuo/Qwen4-35B-A3B-qwen4_fast --track iq3_xxs \
  --max-seq 65536 --kv int8 --expert-profile profiles/expert_profile_q4ep.bin \
  --mode "${Q4F_MODE:-hybrid}" --reasoning-effort off
