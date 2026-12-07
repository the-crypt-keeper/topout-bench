// Boards drawn on canvas. A board is 200 characters, '#' filled, '.' empty; '@' is drawn as the falling piece.
window.dash_clientside = window.dash_clientside || {};
(function () {
  const INK = {"#": "#2a78d6", "@": "#8a8984"}, SEALED = "#eb6834", EMPTY = "#fcfcfb";
  function sealed(b) {                       // the ledger's flood: from the top row, down and sideways, never up
    const seen = new Set(), q = [];
    for (let c = 0; c < 10; c++) if (b[c] !== "#") { seen.add(c); q.push(c); }
    while (q.length) {
      const i = q.pop(), r = Math.floor(i / 10), c = i % 10;
      for (const [a, d] of [[r + 1, c], [r, c - 1], [r, c + 1]]) {
        const j = a * 10 + d;
        if (a < 20 && d >= 0 && d < 10 && b[j] !== "#" && !seen.has(j)) { seen.add(j); q.push(j); }
      }
    }
    return i => b[i] !== "#" && !seen.has(i);
  }
  function draw(cv, b) {
    const n = cv.width / 10, x = cv.getContext("2d"), s = sealed(b);
    x.fillStyle = EMPTY; x.fillRect(0, 0, cv.width, cv.height);
    for (let i = 0; i < 200; i++) {
      const fill = INK[b[i]] || (s(i) ? SEALED : null);
      if (fill) { x.fillStyle = fill; x.fillRect((i % 10) * n, Math.floor(i / 10) * n, n - 1, n - 1); }
    }
  }
  function when(id, f, tries = 40) {         // the canvas may land just after its data does
    const e = document.getElementById(id);
    if (e) f(e); else if (tries) setTimeout(() => when(id, f, tries - 1), 25);
  }
  window.dash_clientside.topout = {
    arm: function (k, data) {               // every game's board at piece k
      if (!data) return "";
      data.arms.forEach((arm, j) => arm.games.forEach((g, i) => {
        const last = g.boards.length, at = Math.min(k, last) - 1;
        when(`b-${j}-${i}`, cv => draw(cv, g.boards[at]));
        when(`g-${j}-${i}`, a => { a.className = k > last ? "over" : ""; });
        when(`t-${j}-${i}`, t => { t.textContent = k > last ? (g.survived ? "finished" : "out at " + last) : "lines " + g.lines[at]; });
      }));
      return "piece " + k;
    },
    narrow: function () {                    // a phone-sized window, and again whenever it crosses the line
      const m = window.matchMedia("(max-width: 800px)");
      if (!window.topoutNarrow) {
        window.topoutNarrow = true;
        m.addEventListener("change", e => window.dash_clientside.set_props("narrow", {data: e.matches}));
      }
      return m.matches;
    },
    top: function (search) {                 // a different arm, game or piece starts at its top; a changed choice stays put
      const q = new URLSearchParams(search), at = ["arm", "game", "piece"].map(k => q.get(k)).join("|");
      if (window.topoutPlayer && window.topoutPlayer.at !== at) { window.topoutPlayer.worker.terminate(); window.topoutPlayer = null; }
      if (window.topoutAt !== undefined && window.topoutAt !== at) window.scrollTo(0, 0);
      window.topoutAt = at;
      return "";
    },
    step: function (n, k, off, max) {         // play: advance the slider until the last piece
      const nu = window.dash_clientside.no_update;
      return !off ? (k < max ? [k + 1, nu, nu] : [nu, true, "Play"]) : [nu, true, "Play"];
    },
    toggle: function (clicks, disabled, k, max) {
      const nu = window.dash_clientside.no_update;
      if (!clicks) return [nu, nu, nu];
      return disabled ? [false, "Pause", k >= max ? 1 : nu] : [true, "Play", nu];
    },
    video: function (game) {                 // the game page's player: nes/worker.js plays, this drives it
      if (!game) return "";
      if (window.topoutPlayer) window.topoutPlayer.worker.terminate();
      const q = new URLSearchParams(location.search), here = ["arm", "game", "piece"].map(k => q.get(k)).join("|");
      when("video", canvas => {
        const base = document.querySelector("link[href*='style.css']").href.replace(/style\.css.*$/, "") + "nes/";
        const worker = new Worker(base + "worker.js"), $ = id => document.getElementById(id);
        const starts = [], total = game.ticks.reduce((n, t) => (starts.push(n), n + t[1]), 0);
        const P = window.topoutPlayer = {worker, at: here, playing: false, piece: null, checked: 0};
        const bar = $("v-bar"), band = document.createElement("i"), range = document.createElement("input");
        Object.assign(range, {type: "range", min: 0, max: total, step: 1, value: 0, disabled: true});
        bar.replaceChildren(band, range);
        const tickAt = f => { let lo = 0, hi = starts.length - 1; while (lo < hi) { const m = (lo + hi + 1) >> 1; if (starts[m] <= f) lo = m; else hi = m - 1; } return lo; };
        const fig = () => document.querySelector(".game-fig .js-plotly-plot");
        const mark = f => {
          const t = game.ticks[tickAt(f)];
          $("v-label").textContent = `piece ${t[2]} · lines ${t[3]}` + (f > P.checked ? " · checking up to here…" : "");
          const open = $("v-open");
          if (open) { open.textContent = `Open piece ${t[2]}: its thinking and presses`; open.dataset.piece = t[2]; }
          if (t[2] !== P.piece && fig() && window.Plotly) {
            P.piece = t[2];
            Plotly.relayout(fig(), {shapes: [{type: "line", xref: "x", yref: "paper", x0: t[2], x1: t[2], y0: 0, y1: 1, line: {color: "#0b0b0b", width: 1.5}}]});
          }
        };
        const seek = f => { worker.postMessage({seek: f}); range.value = f; mark(f); };
        worker.onerror = e => { $("v-note").textContent = "The player failed to start: " + e.message; };
        worker.onmessage = ({data: m}) => {
          if (m.ready) { $("v-play").disabled = false; range.disabled = false; $("v-note").textContent = "Played back in the emulator from the journal's buttons, and checked against it at every press. The shaded part of the bar is checked."; }
          if (m.at !== undefined) {
            if (!P.dragging) { range.value = m.at; mark(m.at); }
            P.checked = m.checked;
            band.style.width = (100 * m.checked / (total || 1)) + "%";
            if (P.playing !== m.playing) { P.playing = m.playing; $("v-play").textContent = m.playing ? "Pause" : "Play"; }
          }
          if (m.error) $("v-note").textContent = typeof m.error === "string" ? "Could not play this game: " + m.error :
            `The replay leaves the journal at piece ${game.ticks[m.error.tick][2]} (${m.error.why}), so it stops there.`;
        };
        $("v-note").textContent = "Fetching the emulator, and the game's ROM from gym-tetris on PyPI…";
        const off = canvas.transferControlToOffscreen();
        worker.postMessage({init: {canvas: off, game, base}}, [off]);
        $("v-play").onclick = () => worker.postMessage({play: !P.playing});
        document.querySelectorAll(".v-speed").forEach(b => b.onclick = () => {
          document.querySelectorAll(".v-speed").forEach(x => x.classList.toggle("on", x === b));
          worker.postMessage({speed: +b.dataset.speed});
        });
        $("v-open").onclick = e => {           // as a dcc.Link navigates: no reload
          e.preventDefault();
          const u = new URLSearchParams(location.search);
          u.set("piece", e.target.dataset.piece || 1);
          window.history.pushState({}, "", "?" + u.toString());
          window.dispatchEvent(new CustomEvent("_dashprivate_pushstate"));
        };
        range.oninput = () => { P.dragging = true; seek(+range.value); };
        range.onchange = () => { P.dragging = false; };
        (function attach(tries) {              // click a piece on the chart: play from its first press (once Plotly has drawn it)
          const gd = fig();
          if (!(gd && gd.on)) return tries && setTimeout(() => attach(tries - 1), 100);
          gd.on("plotly_click", e => {
            const k = game.ticks.findIndex(t => t[2] === e.points[0].x);
            if (k >= 0) seek(starts[k]);
          });
        })(100);
      });
      return "";
    },
    boards: function (data) {                // [[canvas id, board], ...]
      (data || []).forEach(([id, b]) => when(id, cv => draw(cv, b)));
      return "";
    }
  };
})();
