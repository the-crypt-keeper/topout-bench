// The game page's player: owns the emulator and the canvas (an OffscreenCanvas), so the page never waits on it. One
// emulator checks the game against its journal, ahead of the other, which plays; a seek past what is checked waits there. Messages in: init, play, pause, seek,
// speed. Out: ready, at (the frame shown), checked (how far the check has reached), error.
"use strict";
const FPS = 60.0988;
let M, check, player, ctx, image, playing = false, speed = 1, at = 0, shown = -1, last = 0, posted = 0;

self.onmessage = async ({data}) => {
  try {
    if (data.init) return await init(data.init);
    if (data.speed) speed = data.speed;                // may come while the emulator still loads
    if (!check) return;
    if (data.play !== undefined) { playing = data.play && !check.error; last = performance.now(); if (at >= end()) at = 0; }
    if (data.seek !== undefined) { at = Math.max(0, Math.min(data.seek, check.inputs.length)); show(Math.min(Math.floor(at), end())); }
    wake();
  } catch (e) { self.postMessage({error: String(e && e.message || e)}); }
};

async function init({canvas, game, base}) {
  importScripts(base + "nes.js", base + "tetris.js");
  const T = self.topoutTetris;
  M = await NesModule();
  const rom = await T.rom(async u => { const r = await fetch(u); if (!r.ok) throw new Error(`PyPI answered ${r.status}`); return r.arrayBuffer(); });
  check = new T.Check(new T.Tetris(M, rom), game);
  player = new T.Tetris(M, rom);
  ctx = canvas.getContext("2d");
  image = ctx.createImageData(256, 240);
  show(0);
  self.postMessage({ready: true});
  wake();
}

const end = () => (check.error ? check.starts[check.error.tick] : check.f);   // nothing past what has been checked

function show(f) {
  const T = self.topoutTetris;
  if (f === shown) return;
  if (f < shown || shown < 0 || f - shown > 2 * T.EVERY) T.seek(player, check, f);
  else for (let i = shown; i < f; i++) player.advance(check.inputs[i]);
  shown = f;
  player.paint(image);
  ctx.putImageData(image, 0, 0);
}

let timer = null;
function wake() { if (!timer) timer = setTimeout(loop, 0); }

function loop() {
  timer = null;
  const now = performance.now();
  if (playing && at < end()) {               // past what is checked, it holds until the check catches up
    at = Math.min(at + (now - last) / 1000 * FPS * speed, end());
    if (at >= end() && check.done) playing = false;
  }
  show(Math.min(Math.floor(at), end()));
  last = now;
  const until = now + 10;                  // the rest of this slice checks ahead
  while (!check.done && performance.now() < until) check.run(30);
  if (now - posted > 80 || !playing) {
    posted = now;
    self.postMessage({at: Math.floor(at), playing, checked: check.f, done: check.done, error: check.error});
  }
  if (playing || !check.done || shown < Math.floor(at)) timer = setTimeout(loop, playing ? 4 : 0);
}
