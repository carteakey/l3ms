#!/usr/bin/env bash
# PR #15 on upstream v2.0.2. Run only with llama-swap stopped. 26 of 28 layers pinned = one large and one small group.
cd "$(dirname "$0")"
export V21_NEW=$PWD/../pr15/build-cuda/bin V21_PIN_LAYERS=26 V21_TEMPLATE=$PWD/../pr15/tree/models/templates/mistralai-NemoChonk.jinja PYTHONDONTWRITEBYTECODE=1
O=/home/kchauhan/repos/l3ms/logs/results/megachonk-v21-20261221
show() { grep -oE '"(arm|rc|ok|error|steady_mean|pp4k|pp16k|pp48k|slots|pinned|min_ram|peak_vram)": [^,}]+|KLD: +[0-9.]+|Same top p: [0-9.]+|"prefill_stream": [^}]+' | paste -sd' '; }
S='LLAMA_MOE_PREFILL_STAGE_OVERLAP=1'
for a in new:1k:1024:$S new:4k:2048:$S new:4k:2048:LLAMA_MOE_PREFILL_STREAM=0; do python3 -u bench.py kld pr15 $a 2>&1 | show; done
for a in overlap stream_off pin0; do python3 -u bench.py serve pr15 $a 2>&1 | show; done
grep -hE 'leasing largest|streaming disabled' $O/*pr15*.log | cut -c1-230 | sort | uniq -c
echo '--- pin0'; grep -hE 'partial-pin|pin: |ubatches of up to' $O/pin0.pr15.server.log | cut -c1-230
echo PR15_DONE
