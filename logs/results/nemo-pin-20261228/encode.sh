#!/usr/bin/env bash
set -euo pipefail
[[ ${L3MS_HEAVY_SLOT_HELD:-0} == 1 ]]
D=$(cd "$(dirname "$0")" && pwd)
E=$PWD/vendor/llama.cpp-chonk-v21
out=${1:?new results directory}
mkdir "$out"
bench-models/bench-env.sh --frontmatter > "$out/bench.env"
g++ -std=c++17 -I"$E/include" -I"$E/tools/mtmd" -I"$E/ggml/include" "$D/encode.cpp" -L"$E/build/bin" -Wl,-rpath-link,"$E/build/bin" -lmtmd -lllama -o "$out/encode"
shift
if (( $# == 0 )); then set -- stock patch patch2 stock2 resident cpu no-fa; fi
for tag in "$@"; do
    lib=$E/build/bin
    mode=demand
    if [[ $tag == patch* ]]; then lib=$D/lib:$lib; fi
    if [[ $tag == resident || $tag == cpu || $tag == no-fa ]]; then mode=$tag; fi
    export LD_LIBRARY_PATH="$lib"
    ldd "$out/encode" | grep libmtmd > "$out/$tag.library"
    "$out/encode" /mnt/media/models/NemoChonk-Nano-95B-A7B-Preview-MXFP4_MOE-00001-of-00002.gguf \
        "$HOME/models/AtomicChat/mmproj-NemoChonk-Nano-95B-A7B-Preview-BF16.gguf" "$out/$tag-" "$mode" \
        logs/results/nemochonk-iq3s-vision-20261224/dashboard.png docs/screenshots/l3ms-chat.png docs/challenges/cyberpunk_reference.png \
        > "$out/$tag.times" 2> "$out/$tag.log"
    tail -1 "$out/$tag.times"
done
