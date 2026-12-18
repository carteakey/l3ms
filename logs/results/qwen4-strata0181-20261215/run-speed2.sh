#!/usr/bin/env bash
cd /home/kchauhan/repos/l3ms
export SUITE=/home/kchauhan/repos/l3ms/bench-models/qwen4-quick-suite.py OUT=/home/kchauhan/repos/l3ms/logs/results/qwen4-strata0181-20261215/speed2 SAMPLE=1
export ARMS="b0177=strata:/mnt/media/models/strata-data/staging-0.1.81/cfg-0177-base.json:/home/kchauhan/repos/l3ms/vendor/strata-q4-next/components/control/0.1.78/serve/server.py q0181=strata:/mnt/media/models/strata-data/staging-0.1.81/cfg-q0181-base.json:/mnt/media/models/strata-data/staging-0.1.81/control/serve/server.py q0181f=strata:/mnt/media/models/strata-data/staging-0.1.81/cfg-q0181-fast.json:/mnt/media/models/strata-data/staging-0.1.81/control/serve/server.py b0177b=strata:/mnt/media/models/strata-data/staging-0.1.81/cfg-0177-base.json:/home/kchauhan/repos/l3ms/vendor/strata-q4-next/components/control/0.1.78/serve/server.py"
exec bash bench-models/bench-qwen4-speed-ab.sh
