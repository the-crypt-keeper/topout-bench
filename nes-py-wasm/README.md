# nes-py-wasm

nes-py's emulator core, compiled to WebAssembly so the Explorer's game page can play a game again in the browser.

    source ~/emsdk/emsdk_env.sh     # emsdk 4.0.10: git clone https://github.com/emscripten-core/emsdk ~/emsdk; ./emsdk install 4.0.10; ./emsdk activate 4.0.10
    ./build.sh                      # writes ../topout/explore_assets/nes/nes.js

Contract. Reads the nes-py 9.0.1 sdist from PyPI (checked by sha256) and `bridge.cpp`; writes the one file `nes.js`, the
wasm inside it. The built file is checked in so the Explorer serves it with no build step; this folder is how to make it
again. Nothing here holds or fetches a ROM.

- **Why the C++ and not Python.** nes-py is a C++ emulator under a thin Cython wrapper. The Python a replay needs
  (gym-tetris's start-up and the button playback) is about thirty lines, ported in `../topout/explore_assets/nes/tetris.js`.
  Pyodide would have meant tens of MB and a custom nes-py wheel pinned to one Pyodide release.
- **Why it can be trusted.** The same nes-py version that played the games, the same C++. The port is checked, not
  trusted: the browser compares every tick with the journal (pieces, lines, board) and stops at the first that disagrees.
  `tests/test_replay.py` runs it under node against a game topout-play just wrote, and against a changed copy.
- **`bridge.cpp`** is the C face of `NES::Emulator`: what `nes_py/_native.pyx` calls, by the same names.
- **The stack is 1 MB** (`-sSTACK_SIZE`): an emulator snapshot is built on the stack, and the 64 KB default overflows.
- **Speed** is nes-py's own, about 600 frames a second on one core, wasm and native alike: ten times game speed.

The ROM comes to the browser from gym-tetris's wheel on PyPI, fetched by the page itself and checked against the one
the games were played with; we never serve it. nes-py is MIT (`../topout/explore_assets/nes/LICENSE-nes-py`).
