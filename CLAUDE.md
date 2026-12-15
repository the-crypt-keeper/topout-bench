# topout-bench

LLMs play NES Tetris (tetris100: 100 pieces or top-out) through tool calls, one tool per button. Read README.md and
docs/ (run, read, why). This file is for whoever works on the code: where the project stands and the rules it keeps.

Public MIT repo. No ROM here or in the dataset (gym-tetris ships it); keep the no-affiliation line. The Explorer never serves
the ROM either: its game page fetches gym-tetris's wheel from PyPI in the browser (nes-py-wasm/README.md).

## Where it stands

- **Driver (`topout-play.py`, `topout/game.py`, `prompt.py`, `parallel.py`): mature.** Games pool with recorded ones
  only while the v1 text, tools, timing and journal format stay byte-identical (tests/test_prompt.py). Do not change
  any of them in passing. One deliberate change: the out-of-room rule on 2026-11-28 (no cap, no retries), and on 2026-11-30 a request
  that produced no result is sent again (at most twice; it selects nothing). For an arm that
  touched the old cap, runs on either side of it are different benches.
- **Dataset: public**, `mike-ravkine/topout-bench-results`. `viewer: false`, no Parquet.
- **Analysis: converged** on `topout-explore` (interactive) and `topout-plot` (the same figures as images and tables), plus
  `topout-video`, and `topout-nudge` (what a nudged reply held instead of a call, by stdlib parsers; text, not token IDs).

## Architecture rules

- The player plays and journals; it computes no statistic. Every count, rate or plot is an analysis script over
  journals. `summary` says only how the game ended.
- Nothing but `topout/journals.py` opens a journal. It reads `journal.jsonl` and published `*.jsonl.gz` alike.
- `topout/`: `ledger.py` (board -> regions, burden), `decisions.py` (reply counts by phase), `store.py` (digests + cache),
  `data.py` (arms), `index.py` (labels, ladders), `figures.py` (every figure, plotly), `calls.py` (what is a reply),
  `compare.py` (two arms' columns against their self bands).
  `topout-explore` and `topout-plot` share all of it: a number or a figure exists once.
- Every script and module opens with a Contract docstring: what it reads, writes and does not do. Keep it true.
- No provenance fields in journals; recipe provenance belongs to whoever ran the game. No derived table is stored or
  published: pieces are recomputed from journals (store.py's cache makes it seconds).
- Scripts that did not earn their place are deleted, not listed: git history keeps them. Prefer removing a view to
  keeping one nobody reads.

## The data

A journal nests game (`run` + `summary`) > piece (one conversation, starts at `conv_reset: "new piece"`) > reply (first
tick carries reasoning / content / tool_calls / usage; `capped` and `reply` records pressed nothing) > tick (one
press: board before it, action, frames, `inputs`). Boards are shown *before* each press.

- A piece's spawn board is the board at its first tick. The last piece has no board after it; only the
  lines it cleared are known (from the summary).
- A spawn board where the piece overlaps the stack is ordinary Tetris near top-out: kept, with the piece's cells counted as
  occupied (`ledger.spawn_board`), so a top-out's last board is 20 rows by construction (docs/why.md). No change in sealed cells is read into or out of one.
- No output cap and no reply retried (from 2026-11-28): a cap, a retry or a special first turn each pick which replies survive,
  and what survives is a cherry-pick of the planning distribution. Out of room is `wait` and a fresh conversation, on every
  turn; topout sends no cap, so a reply cut off (`finish_reason` length) is out of room. Older runs were capped and
  retried, as their run record's `on_length` says; an arm whose planning truncation under that rule is more than a trace is rerun, not read, and the rerun replaces
  it in the dataset (`topout-publish --replace`).
- A shared seed fixes only the first 2-3 pieces; the deal then depends on frame count. Games are not paired.

## Reading the data

docs/why.md is the record of what was tried, what failed and the rules that came out of it. Read it before adding or changing
a measure or a view; docs/read.md says what each view means. Add to both when you decide something. The rules most easily
broken: never pool planning with execution or survivors with top-outs; no clock on an axis; filtering never changes what a
number means; overlap of intervals says nothing; no model, label or effort fact in a script.

**No moving figures in README, CLAUDE.md or docs/ (operator).** Nothing that more data would make wrong: no counts of arms,
games or pieces, no dataset size, no arm's burden, share or rank, no "the only" or "every other model". They are always
stale, and anyone who wants them looks at the data. Say what happens and why, name an arm as an example if it helps, and
keep to numbers that cannot move: the rules of the game, arithmetic, design constants, closed experiments. The pictures in
www/img (one set, for the site and the docs alike) are snapshots and say so; regenerate one when its view changes, not when the data does.

## The Explorer (`topout-explore.py`)

Dash on waitress, reading a local dataset through `topout/store.py` (a cache that rebuilds; nothing derived is published).
Levels: arms > arm (up to 4 side by side on one scrubber and scale) > game > piece. The first page's filter changes what is drawn, never
what a number means. The address is the only state; `dcc.Location` needs `refresh="callback-nav"` or every choice reloads
the page. Every link comes from `link()` and starts with `PREFIX` (`--prefix`, `/explorer/` on the site); a callback that sets
the address returns `search_of(...)`, never a hand-made path. Phones get their own figures (`narrow`), with a line steering to a larger screen where that costs something. On a phone a tap
is the only hover: tapping a plot point or a game mark peeks (the `#peek` bar, boards.js), and a second tap opens it.
Board colours and the flood in explore_assets/boards.js mirror topout/ledger.py. The game page plays the game in
nes-py compiled to WebAssembly (`nes-py-wasm/` builds the checked-in `explore_assets/nes/nes.js`; `nes/tetris.js` mirrors
gym-tetris's start and topout-video's replay checks, `nes/worker.js` plays). Change any of them and `tests/test_replay.py` says
whether games still replay. Piece search: held off.

## The site (`www/`)

Static, self-contained, served as the root of topoutbench.com (`python3 -m http.server -d www` to look). It follows
reasonscape's `www/index.html` style. Same rule as the docs: no moving figures; `img/` are snapshots, the docs' too: `topout-plot --bare`, the page around them giving title and note. `replay.js` holds two
recorded games' boards. It links to the live Explorer at `/explorer/`. "How a model plays" is a real piece's conversation (piece
31 of a Claude Haiku 5.5 medium game), generated from its journal and pasted in, never typed.

## Working here

    uv sync; uv run pytest          # minutes, not seconds: tests/test_play.py plays emulated games against a fake engine

Before refactoring a figure, hash `fig.to_json()` for every figure on the dataset before and after: that is how the move to
figures.py was checked. Drive the Explorer in a real browser after touching it; tests do not see layout or JavaScript.

**Phone width is 360 CSS px** (the narrowest current phone; iPhone 16 and Pixel 8 are 393-412), for the site and the
Explorer alike: it must not scroll sideways there. Desktop is 1280. The Explorer's phone layout starts below 800 px; 360 is
the width to check, not a breakpoint. Check with a real viewport (Playwright `new_page(viewport={"width": 360, ...})`, via
`uvx --with playwright`), never `chrome --window-size`: desktop Chrome will not lay out narrower than about 500 px, and
the screenshot is cropped to the size asked for, which looks like overflow that is not there.
