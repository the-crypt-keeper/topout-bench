// A recorded game played again in nes-py's emulator (nes.js, built by nes-py-wasm/), frame by frame, checked
// against its journal at every tick. Mirrors gym-tetris's start (TetrisEnv.__init__ and reset(seed)) and
// topout-video's replay: the first tick that disagrees refuses the game.
(function (root) {
  "use strict";
  const ROM_URL = "https://files.pythonhosted.org/packages/46/3e/966bafab15d97335d572cd640f30506d5d04de9871fefceca27cc485f29a/gym_tetris-4.0.0-py3-none-any.whl";
  const ROM_PATH = "gym_tetris/_roms/Tetris.nes";
  const ROM_SIZE = 49168, ROM_FNV = 0x5b2a47d7;  // FNV-1a of the ROM's bytes: a check that needs no secure context
  // topout/game.py: (row, col) offsets of each orientation's cells from (y, x) at 0x41/0x40
  const CELLS = [[[-1,0],[0,-1],[0,0],[0,1]], [[-1,0],[0,0],[0,1],[1,0]], [[0,-1],[0,0],[0,1],[1,0]], [[-1,0],[0,-1],[0,0],[1,0]],
    [[-1,0],[0,0],[1,-1],[1,0]], [[-1,-1],[0,-1],[0,0],[0,1]], [[-1,0],[-1,1],[0,0],[1,0]], [[0,-1],[0,0],[0,1],[1,1]],
    [[0,-1],[0,0],[1,0],[1,1]], [[-1,1],[0,0],[0,1],[1,0]], [[0,-1],[0,0],[1,-1],[1,0]], [[0,0],[0,1],[1,-1],[1,0]],
    [[-1,0],[0,0],[0,1],[1,1]], [[-1,0],[0,0],[1,0],[1,1]], [[0,-1],[0,0],[0,1],[1,-1]], [[-1,-1],[-1,0],[0,0],[1,0]],
    [[-1,1],[0,-1],[0,0],[0,1]], [[-2,0],[-1,0],[0,0],[1,0]], [[0,-2],[0,-1],[0,0],[0,1]]];
  const EVERY = 60;                            // frames between saved states, for seeking

  function fnv(s) {                           // topout/store.py fnv
    let h = 0x811c9dc5;
    for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 0x01000193) >>> 0;
    return h;
  }

  function fnvBytes(a) {
    let h = 0x811c9dc5;
    for (let i = 0; i < a.length; i++) h = Math.imul(h ^ a[i], 0x01000193) >>> 0;
    return h;
  }

  // The ROM, out of gym-tetris's wheel on PyPI (never served by us), checked against the one the games were played with.
  async function rom(fetchBytes) {
    const zip = new Uint8Array(await fetchBytes(ROM_URL)), v = new DataView(zip.buffer);
    let e = zip.length - 22;
    while (v.getUint32(e, true) !== 0x06054b50) e--;
    let at = v.getUint32(e + 16, true);
    for (let n = v.getUint16(e + 10, true); n--; ) {
      const method = v.getUint16(at + 10, true), size = v.getUint32(at + 20, true), nlen = v.getUint16(at + 28, true),
            xlen = v.getUint16(at + 30, true), clen = v.getUint16(at + 32, true), local = v.getUint32(at + 42, true);
      const name = new TextDecoder().decode(zip.subarray(at + 46, at + 46 + nlen));
      if (name === ROM_PATH) {
        const start = local + 30 + v.getUint16(local + 26, true) + v.getUint16(local + 28, true);
        let data = zip.subarray(start, start + size);
        if (method === 8) data = new Uint8Array(await new Response(new Blob([data]).stream().pipeThrough(new DecompressionStream("deflate-raw"))).arrayBuffer());
        if (data.length !== ROM_SIZE || fnvBytes(data) !== ROM_FNV) throw new Error("the ROM in gym-tetris 4.0.0 is not the one these games were played with");
        return data;
      }
      at += 46 + nlen + xlen + clen;
    }
    throw new Error("no ROM in the gym-tetris wheel");
  }

  class Tetris {
    constructor(M, romBytes) {
      this.M = M;
      M.FS.writeFile("/Tetris.nes", romBytes);
      const name = new TextEncoder().encode("/Tetris.nes\0"), p = M._malloc(name.length);
      M.HEAPU8.set(name, p);
      this.e = M._nes_new(p);
      M._free(p);
      this.ramAt = M._nes_ram(this.e);
      this.screenAt = M._nes_screen(this.e);
    }
    get ram() { return this.M.HEAPU8.subarray(this.ramAt, this.ramAt + 0x800); }
    advance(b) { this.M._nes_frame_advance(this.e, b); }
    seed(a, b) { const r = this.ram; r[0x17] = a; r[0x18] = b; }
    start(bytes) {                            // TetrisEnv.__init__ (deterministic), then reset(seed)
      this.M._nes_reset(this.e);
      for (let i = 0; i < 14; i++) { this.seed(0, 0); this.advance(0); }
      while (this.ram[0xc0] <= 3) { this.seed(0, 0); this.advance(8); this.advance(0); }
      this.M._nes_backup(this.e);
      this.M._nes_restore(this.e);
      for (let i = 0; i < 14; i++) { this.seed(bytes[0], bytes[1]); this.advance(0); }
    }
    get over() { return this.ram[0x58] !== 0; }
    bcd(at, n) { const r = this.ram; let v = 0; for (let i = 0; i < n; i++) v += (10 ** (2 * i + 1)) * (r[at + i] >> 4) + (10 ** (2 * i)) * (r[at + i] & 15); return v; }
    get lines() { return this.bcd(0x50, 2); }
    get pieces() { let n = 0; for (let k = 0; k < 7; k++) n += this.bcd(0x3f0 + 2 * k, 2); return n; }
    board() {                                 // topout/game.py board_text, rows joined
      const r = this.ram, g = [];
      for (let i = 0; i < 200; i++) g.push(r[0x400 + i] !== 239 ? "#" : ".");
      const o = r[0x42];
      if (r[0x48] === 1 && o < 19) for (const [dy, dx] of CELLS[o]) {
        const y = r[0x41] + dy, x = r[0x40] + dx;
        if (y >= 0 && y < 20 && x >= 0 && x < 10) g[y * 10 + x] = "@";
      }
      return g.join("");
    }
    save() { return this.M._nes_snapshot(this.e); }
    load(s) { this.M._nes_load(this.e, s); }
    paint(image) {                            // image: an ImageData 256x240
      const px = this.M.HEAPU32.subarray(this.screenAt >> 2, (this.screenAt >> 2) + 256 * 240), d = image.data;
      for (let i = 0, j = 0; i < px.length; i++, j += 4) { const v = px[i]; d[j] = v >> 16 & 255; d[j + 1] = v >> 8 & 255; d[j + 2] = v & 255; d[j + 3] = 255; }
    }
  }

  // The game's buttons, frame by frame, and the frame each tick starts at: known from the journal before anything runs.
  function timeline(game) {
    const inputs = [], starts = [];
    for (const [runs] of game.ticks) { starts.push(inputs.length); for (const [b, n] of runs) for (let i = 0; i < n; i++) inputs.push(b); }
    return {inputs: Uint8Array.from(inputs), starts};
  }

  // Plays the game through in chunks (run), checking each tick as it reaches it and saving the emulator every EVERY
  // frames. `f` is how far it has checked; `error` is the first disagreement, after which it stops.
  class Check {
    constructor(t, game) {
      Object.assign(this, timeline(game), {t, game, f: 0, k: 0, saves: [], error: null});
      t.start(game.seed);
      this.saves.push(t.save());
    }
    get done() { return this.error !== null || this.k >= this.game.ticks.length && this.f >= this.inputs.length; }
    tick() {                                  // the checks of tick k, made when its first frame is reached
      const t = this.t, [, frames, pieces, lines, board] = this.game.ticks[this.k];
      if (t.pieces !== pieces || t.lines !== lines) return `pieces/lines ${t.pieces}/${t.lines}, the journal says ${pieces}/${lines}`;
      if (board !== null && fnv(t.board()) !== board) return "the board is not the journal's";
      const end = this.starts[this.k] + frames;
      if (end !== (this.k + 1 < this.starts.length ? this.starts[this.k + 1] : this.inputs.length)) return "frames do not add up";
      return null;
    }
    run(n) {
      const t = this.t;
      for (let i = 0; i < n && !this.done; ) {
        while (this.k < this.starts.length && this.starts[this.k] === this.f) {
          const why = this.tick();
          if (why) { this.error = {tick: this.k, why}; return; }
          this.k++;
        }
        if (this.f >= this.inputs.length) break;
        if (t.over) { this.error = {tick: this.k - 1, why: "the game ended before the journal's buttons did"}; return; }
        t.advance(this.inputs[this.f++]); i++;
        if (this.f % EVERY === 0) this.saves.push(t.save());
      }
    }
  }

  // Put a second emulator at frame f, from the checker's nearest saved state.
  function seek(t, check, f) {
    const k = Math.min(Math.floor(f / EVERY), check.saves.length - 1);
    t.load(check.saves[k]);
    for (let i = k * EVERY; i < f; i++) t.advance(check.inputs[i]);
  }

  const api = {rom, Tetris, Check, timeline, seek, fnv, EVERY};
  if (typeof module !== "undefined") module.exports = api; else root.topoutTetris = api;
})(typeof window !== "undefined" ? window : globalThis);
