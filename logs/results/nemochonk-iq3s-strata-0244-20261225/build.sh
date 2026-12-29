#!/usr/bin/env bash
# Build Strata 0.2.44 + our patches beside the live engine. No benchmark may run meanwhile.
set -euo pipefail; cd /home/kchauhan/repos/l3ms/vendor/strata-ncx-0244; export PATH=/opt/cuda/bin:$PATH TMPDIR=$HOME/.cache/l3ms-refresh/tmp; mkdir -p "$TMPDIR"
nice -n 15 cmake -G Ninja -S engine/src/nemochonk -B build-ada -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=89 -DCMAKE_CUDA_COMPILER=/opt/cuda/bin/nvcc -DNCX_FLEET_RPATH=ON > build-ada.cmake.log 2>&1 || { tail -20 build-ada.cmake.log; exit 1; }
nice -n 15 ninja -C build-ada -j 4 ncx ncx_vision_test > build-ada.ninja.log 2>&1 || { tail -30 build-ada.ninja.log; exit 1; }
ln -sfn ncx build-ada/strata-nemochonk; build-ada/ncx --version || true; ls -la build-ada/ncx
