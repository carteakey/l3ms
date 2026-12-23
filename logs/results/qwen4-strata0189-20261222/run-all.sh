#!/usr/bin/env bash
cd /home/kchauhan/repos/l3ms; source bench-models/bench-env.sh; require_router_down || exit 1
S=vendor/strata-q4-next/components/control
export SUITE=/home/kchauhan/repos/l3ms/logs/results/qwen4-strata0189-20261222/suite.py OUT=/home/kchauhan/repos/l3ms/logs/results/qwen4-strata0189-20261222/speed SAMPLE=1
ARMS="cur1=strata:/home/kchauhan/repos/l3ms/logs/results/qwen4-strata0189-20261222/cfg-cur1.json:$PWD/$S/0.1.82/serve/server.py new=strata:/home/kchauhan/repos/l3ms/logs/results/qwen4-strata0189-20261222/cfg-new.json:$PWD/$S/0.1.90/serve/server.py newstock=strata:/home/kchauhan/repos/l3ms/logs/results/qwen4-strata0189-20261222/cfg-newstock.json:$PWD/$S/0.1.90/serve/server.py cur2=strata:/home/kchauhan/repos/l3ms/logs/results/qwen4-strata0189-20261222/cfg-cur2.json:$PWD/$S/0.1.82/serve/server.py" bash bench-models/bench-qwen4-speed-ab.sh
echo SPEED_DONE; bash /home/kchauhan/repos/l3ms/logs/results/qwen4-strata0189-20261222/run-kld-gate.sh; echo ALL_DONE
