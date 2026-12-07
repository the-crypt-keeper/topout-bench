#!/usr/bin/env bash
# Build ../topout/explore_assets/nes/nes.js: nes-py's emulator core compiled to WebAssembly (one file, the wasm inside).
#
#   ./build.sh              # needs emcc on PATH: source ~/emsdk/emsdk_env.sh (emsdk 4.0.10 built the checked-in file)
#
# Reproducible from pinned inputs: the nes-py sdist below (checked by sha256), bridge.cpp, and these flags.
set -euo pipefail
cd "$(dirname "$0")"

NES_PY=9.0.1
URL=https://files.pythonhosted.org/packages/source/n/nes-py/nes_py-$NES_PY.tar.gz
SHA=f9aafc42a90600af39e844b6c0a153fdfc2b7635997cb70be345c22e58b4557b
OUT=../topout/explore_assets/nes/nes.js

command -v emcc >/dev/null || { echo "emcc not on PATH: source ~/emsdk/emsdk_env.sh" >&2; exit 1; }
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
curl -sSL -o "$work/src.tar.gz" "$URL"
echo "$SHA  $work/src.tar.gz" | sha256sum -c --quiet
tar xzf "$work/src.tar.gz" -C "$work"
core="$work/nes_py-$NES_PY/nes_emu"

mkdir -p "$(dirname "$OUT")"
emcc -O3 -std=c++14 -I"$core/include" "$core"/src/nes_emu/*.cpp "$core"/src/nes_emu/mappers/*.cpp bridge.cpp \
  -o "$OUT" -sSINGLE_FILE=1 -sMODULARIZE=1 -sEXPORT_NAME=NesModule -sENVIRONMENT=web,worker,node \
  -sALLOW_MEMORY_GROWTH=1 -sSTACK_SIZE=1048576 -sFORCE_FILESYSTEM=1 -sDISABLE_EXCEPTION_CATCHING=0 \
  -sEXPORTED_FUNCTIONS=_nes_new,_nes_free,_nes_reset,_nes_frame_advance,_nes_backup,_nes_restore,_nes_ram,_nes_screen,_nes_snapshot,_nes_load,_nes_snapshot_free,_malloc,_free \
  -sEXPORTED_RUNTIME_METHODS=FS,HEAPU8,HEAPU32
echo "wrote $OUT ($(wc -c < "$OUT") bytes, emcc $(emcc --version | head -1 | grep -o '[0-9]*\.[0-9]*\.[0-9]*' | head -1))"
