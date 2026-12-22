#!/bin/sh
D=$(dirname "$(readlink -f "$0")")
exec g++ -O1 -std=c++17 "$D/plan-graph.cpp" -I"$D/src/src" -I"$D/src/include" -I"$D/src/ggml/include" -I"$D/src/ggml/src" -L"$D/build-cpu/bin" -lllama -lggml -lggml-base -Wl,-rpath,"$D/build-cpu/bin" -o "$D/plan-graph"
