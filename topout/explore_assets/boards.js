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
  // Phones: a tap is the only hover there is, so tapping a plot point or a game's mark peeks at it (a bar at the bottom
  // with an Open button) instead of leaving the page; tapping the same thing again opens it.
  const phone = () => window.matchMedia("(max-width: 800px)").matches;
  function go(href) {                        // as a dcc.Link navigates: no reload
    window.history.pushState({}, "", href);
    window.dispatchEvent(new CustomEvent("_dashprivate_pushstate"));
  }
  let peeked = null;
  function peek(p) {
    const bar = document.getElementById("peek");
    if (!bar) return;
    if (!p) { bar.hidden = true; peeked = null; return; }
    bar.replaceChildren();
    const words = document.createElement("div"), b = document.createElement("b"), t = document.createElement("span");
    b.textContent = p.title; t.textContent = p.text; words.append(b, t);
    const open = document.createElement("a"), close = document.createElement("button");
    open.textContent = "Open"; open.href = p.href; open.className = "btn open";
    open.onclick = e => { e.preventDefault(); peek(null); go(p.href); };
    close.textContent = "×"; close.className = "close"; close.setAttribute("aria-label", "close");
    close.onclick = () => peek(null);
    bar.append(words, open, close);
    bar.hidden = false;
    peeked = p.href;
  }
  document.addEventListener("click", e => {    // a game's mark in the table
    const a = e.target.closest && e.target.closest(".strip a");
    if (!a || !phone()) return;
    const href = a.getAttribute("href");
    if (peeked === href) { peek(null); return; }  // the second tap: let the link open it
    e.preventDefault(); e.stopPropagation();
    const row = a.closest("tr"), name = row && row.querySelector("td.arm a");
    peek({title: name ? name.textContent : "", text: a.title, href});
  }, true);
  window.addEventListener("_dashprivate_pushstate", () => peek(null));
  window.addEventListener("popstate", () => peek(null));

  window.dash_clientside.topout = {
    arm: function (k, data) {               // every game's board at piece k
      if (!data) return "";
      data.arms.forEach((arm, j) => arm.games.forEach((g, i) => {
        const last = g.boards.length, at = Math.min(k, last) - 1;
        when(`b-${j}-${i}`, cv => draw(cv, g.boards[at]));
        when(`g-${j}-${i}`, a => { a.className = k > last ? "over" : ""; });
        when(`t-${j}-${i}`, t => { t.textContent = k > last ? (g.survived ? "alive" : "out at " + last) : "lines " + g.lines[at]; });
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
    scrolled: function (left) {              // the phone's burden panel opens at about 8k tokens per piece
      (function set(tries) {                 // once the figure has its width, or the scroll has nowhere to go
        const el = document.getElementById("burden-scroll");
        if (el && el.scrollWidth - el.clientWidth >= Math.min(left, 1)) { el.scrollLeft = left; if (el.scrollLeft >= Math.min(left, el.scrollWidth - el.clientWidth) - 1) return; }
        if (tries) setTimeout(() => set(tries - 1), 50);
      })(100);
      return "";
    },
    peek: function (p) {                     // a plot point tapped on a phone (the server fills in what it says)
      if (p) {
        if (peeked === p.href) { peek(null); go(p.href); }
        else peek(p);
      }
      return "";
    },
    video: function (game) {                 // the game page's player: nes/worker.js plays, this drives it
      if (!game) return "";
      if (window.topoutPlayer) window.topoutPlayer.worker.terminate();
      const q = new URLSearchParams(location.search), here = ["arm", "game", "piece"].map(k => q.get(k)).join("|");
      when("video", box => {                 // React keeps the box from game to game, so each game gets a new canvas
        const canvas = document.createElement("canvas");
        canvas.width = 256; canvas.height = 240; box.replaceChildren(canvas);
        const base = document.querySelector("link[href*='style.css']").href.replace(/style\.css.*$/, "") + "nes/";
        const worker = new Worker(base + "worker.js"), $ = id => document.getElementById(id);
        const starts = [], total = game.ticks.reduce((n, t) => (starts.push(n), n + t[1]), 0);
        const P = window.topoutPlayer = {worker, at: here, playing: false, piece: null, checked: 0};
        // the chart is the seek bar: frame f sits at its piece's x, spread across the piece's frames
        const first = {}, pieceOf = [];
        game.ticks.forEach((t, k) => { if (!(t[2] in first)) first[t[2]] = starts[k]; pieceOf.push(t[2]); });
        const nums = Object.keys(first).map(Number).sort((a, b) => a - b);
        const tickAt = f => { let lo = 0, hi = starts.length - 1; while (lo < hi) { const m = (lo + hi + 1) >> 1; if (starts[m] <= f) lo = m; else hi = m - 1; } return lo; };
        const xOf = f => {
          const p = pieceOf[tickAt(f)], i = nums.indexOf(p), a = first[p], b = i + 1 < nums.length ? first[nums[i + 1]] : total;
          return p - 0.5 + (b > a ? (f - a) / (b - a) : 0);
        };
        const fOf = x => {
          const p = Math.min(Math.max(Math.round(x), nums[0]), nums[nums.length - 1]), i = nums.indexOf(p);
          if (i < 0) return first[nums[0]];
          const a = first[p], b = i + 1 < nums.length ? first[nums[i + 1]] : total;
          return Math.round(a + Math.min(Math.max(x - (p - 0.5), 0), 1) * (b - a));
        };
        const fig = () => document.querySelector(".game-fig .js-plotly-plot");
        let drawn = "";
        const draw = (f, checked) => {           // the cursor, and the part verified so far
          const gd = fig(), key = Math.round(xOf(f) * 50) + "|" + Math.round(xOf(Math.min(checked, total)) * 10);
          if (!gd || !window.Plotly || !gd._fullLayout || key === drawn) return;
          drawn = key;
          const x0 = nums[0] - 0.5, xc = checked >= total ? nums[nums.length - 1] + 0.5 : xOf(checked);
          Plotly.relayout(gd, {shapes: [
            {type: "rect", xref: "x", yref: "paper", x0, x1: xc, y0: 0, y1: 1, fillcolor: "#2a78d6", opacity: 0.07, line: {width: 0}, layer: "below"},
            {type: "line", xref: "x", yref: "paper", x0: xOf(f), x1: xOf(f), y0: 0, y1: 1, line: {color: "#0b0b0b", width: 2}}]});
        };
        const mark = f => {
          const t = game.ticks[tickAt(f)];
          $("v-label").textContent = `piece ${t[2]} · lines ${t[3]}` + (f > P.checked ? " · verifying up to here…" : "");
          const open = $("v-open");
          if (open) { open.textContent = `Open piece ${t[2]}`; open.dataset.piece = t[2]; }
          P.f = f;
          draw(f, P.checked);
        };
        const seek = f => { worker.postMessage({seek: f}); mark(f); };
        worker.onerror = e => { $("v-note").textContent = "The player failed to start: " + e.message; };
        worker.onmessage = ({data: m}) => {
          if (m.ready) { $("v-play").disabled = false; $("v-note").textContent = "Played back from the journal, with verification. Shaded: verified so far."; }
          if (m.at !== undefined) {
            P.checked = m.checked;
            if (!P.dragging) mark(m.at); else draw(P.f, m.checked);
            if (P.playing !== m.playing) { P.playing = m.playing; $("v-play").textContent = m.playing ? "Pause" : "Play"; }
          }
          if (m.error) $("v-note").textContent = typeof m.error === "string" ? "Could not play this game: " + m.error :
            `The replay leaves the journal at piece ${game.ticks[m.error.tick][2]} (${m.error.why}), so it stops there.`;
        };
        $("v-note").textContent = "Loading the emulator and ROM…";
        $("v-play").disabled = true; $("v-play").textContent = "Play";   // the last game's state, until this one is ready
        mark(0);
        const off = canvas.transferControlToOffscreen();
        worker.postMessage({init: {canvas: off, game, base}}, [off]);
        const on = document.querySelector(".v-speed.on");           // the speed chosen stays chosen
        if (on) worker.postMessage({speed: +on.dataset.speed});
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
        (function attach(tries) {              // press and drag across the chart: seek there, within the piece
          const gd = fig();
          if (!(gd && gd._fullLayout && gd._fullLayout.xaxis)) return tries && setTimeout(() => attach(tries - 1), 100);
          const at = e => { const xa = gd._fullLayout.xaxis, r = gd.getBoundingClientRect(); return xa.p2l(e.clientX - r.left - xa._offset); };
          const inside = e => { const xa = gd._fullLayout.xaxis, r = gd.getBoundingClientRect(), px = e.clientX - r.left - xa._offset; return px >= 0 && px <= xa._length; };
          gd.addEventListener("pointerdown", e => {
            if (!inside(e)) return;
            P.dragging = true; gd.setPointerCapture(e.pointerId); seek(fOf(at(e))); e.preventDefault();
          });
          gd.addEventListener("pointermove", e => { if (P.dragging) seek(fOf(at(e))); });
          const up = () => { P.dragging = false; };
          gd.addEventListener("pointerup", up); gd.addEventListener("pointercancel", up);
          draw(0, 0);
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
