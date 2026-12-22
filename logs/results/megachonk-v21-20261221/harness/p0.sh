#!/usr/bin/env bash
cd "$(dirname "$0")"
while pgrep -f 'gpu/serve2?\.sh' >/dev/null; do sleep 5; done
export V21_PIN_LAYERS=26 PYTHONDONTWRITEBYTECODE=1
exec 9>../.build.lock; flock 9
python3 -u p0_http.py 9>&-
