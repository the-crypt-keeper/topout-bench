"""topout-plot: the Explorer's figures as still images or pages, and their numbers as tables.

    python topout-plot.py burden | games | decisions | moves | compare
        [--dataset DIR] [--arm NAME=PATH[,PATH...] ...] [--only NAME ...] [-o FILE] [--table] [--outcomes] [--bare]

Contract. Reads finished journals (games still running are skipped and counted) through topout/data.py and its cache.
Writes the file named by -o and nothing else; --table and --outcomes print. At least one of them. The figures are
topout-explore's own (topout/figures.py).

-o ends in .png, .svg, .pdf or .webp (drawn by a Chrome or Chromium: one on PATH, or named by BROWSER_PATH, or fetched
once with `plotly_get_chrome`) or .html (no browser, and keeps the hover). --only keeps the arms with that name or whose
name starts with it: "Claude Haiku 5.5" is every effort of it.

  burden     burden against tokens per piece; --perf score or seconds (per piece) in place of burden; --show full ladder,
             best performance or cost frontier; tokens are the mean per piece
  games      every game's burden (--perf: score, seconds), one row per arm, best first
  decisions  planning and execution fingerprints; --table --by-tokens: each phase's replies by token bin, with how many
             of a bin's replies were cut off and how many nudged, and the nudged share's 95% Wilson interval (every reply
             read as an independent draw). --by-tokens 512,8192,... sums the bins between those tokens into one row.
             --outcomes: an arm in one line, its name and a JSON object: burden with its 95% interval, games alive of
             games played, and each phase in a few numbers (decisions.outcome)
  moves      each placement's lines cleared and sealed cells added
  compare    (--table only) every other arm against the first, column by column of the fingerprint: overlap and shift,
             the cross band against each arm's self band, at matched games a side (topout/compare.py)
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from topout import compare, decisions, figures
from topout.data import Data, add_arguments, from_arguments

STILL = (".png", ".svg", ".pdf", ".webp")


def choose(data: Data, only: list[str]) -> list[str]:
    for o in only:
        if not any(n == o or n.startswith(o + " ") for n in data.arms):
            raise SystemExit(f"topout-plot: --only {o!r} matches no arm; the arms are: {', '.join(data.arms)}")
    return [n for n in data.arms if not only or any(n == o or n.startswith(o + " ") for o in only)]


def figure(kind: str, data: Data, names: list[str], show: str, columns: int, bare: bool = False, perf: str = "burden"):
    title, note = figures.NOTES[perf if kind == "burden" else kind]
    if kind == "games" and perf != "burden":
        title = f"Every game: {figures.PERF[perf][0]}"
    caption = figures.captioned if not bare else lambda fig, title, note, width: fig.update_layout(
        width=width, margin=dict(t=max(fig.layout.margin.t or 14, 40)))
    games = [data.arms[n]["games"] for n in names]
    if kind == "burden":
        return caption(figures.burden_figure(data, names, show, perf=perf), title, f"{note} {figures.NOTES[show]}", 1250)
    if kind == "games":
        return caption(figures.games_figure(data, names, perf=perf), title, note, 1250)
    if kind == "decisions":
        return caption(figures.fingerprints(data, names), title, f"{note} {figures.verb_key()}", 1250)
    scale = figures.moves_scale(games)
    panels = [figures.moves_figure(g, scale) for g in games]
    note += " One scale for all panels."
    fig = figures.beside(panels, names, columns)
    return caption(fig, title, note, max(640, 430 * min(columns, len(names))))


def table(kind: str, data: Data, names: list[str], by_tokens: list[int] | None | bool = False) -> None:
    w = max(len(n) for n in names)
    if kind == "burden":
        print(f"{'arm':{w}s}  games  burden  95% of mean     tokens/piece mean        alive   score  s/piece")
        for n in sorted(names, key=lambda n: data.arms[n]["burden"]):
            a = data.arms[n]
            print(f"{n:{w}s}  {len(a['games']):5d}  {a['burden']:6.2f}  [{a['ci']['burden'][0]:5.2f}, {a['ci']['burden'][1]:5.2f}]  {a['mean']:17,.0f}  {a['reached']:11d}  {a['score']:6,.0f}  {a['seconds']:7.2f}")
    elif kind == "games":
        print(f"{'arm':{w}s}  game           burden  pieces  lines  end          sealed cells  truncated  nudged    score  s/piece")
        for n in names:
            for g in data.arms[n]["games"]:
                ps = g["pieces"]
                print(f"{n:{w}s}  {g['key']:13s}  {g['burden']:6.2f}  {len(ps):6d}  {g['lines']:5d}  {'alive' if g['survived'] else 'topped out':11s}  "
                      f"{ps[-1]['sealed']:12d}  {sum(p['truncated'] for p in ps):9d}  {sum(p['nudged'] for p in ps):6d}  {g['score']:6,}  {g['seconds']:7.2f}")
    elif kind == "decisions" and by_tokens is not False:
        print(f"{'arm':{w}s}  phase      tokens from       to  replies  cut off  nudged  nudged share  95% Wilson")
        for n in names:
            for phase, d in zip(figures.PHASE, data.arms[n]["both"]):
                for a, b, replies, cut, nudged in decisions.by_tokens(d, by_tokens):
                    lo, hi = decisions.wilson(nudged, replies)
                    print(f"{n:{w}s}  {phase:9s}  {decisions.bin_edges(a)[0]:11,.0f}  {decisions.bin_edges(b - 1)[1]:7,.0f}  {replies:7d}  "
                          f"{cut:7d}  {nudged:6d}  {nudged / replies:12.1%}  [{lo:5.1%}, {hi:5.1%}]")
    elif kind == "decisions":
        print(f"{'arm':{w}s}  phase      replies      tokens p10/p50/p90/max  truncated  nudged")
        for n in names:
            for phase, d in zip(figures.PHASE, data.arms[n]["both"]):
                ts = sorted(d["tokens"])
                q = "/".join(str(ts[min(len(ts) - 1, int(p * len(ts)))]) for p in (.1, .5, .9, 1)) if ts else "-"
                r = decisions.rates(d)
                print(f"{n:{w}s}  {phase:9s}  {d['n']:7d}  {q:>26s}  {r['truncated']:9.1%}  {r['nudged']:6.1%}")
    elif kind == "compare":
        compare_table(data, names)
    else:
        print(f"{'arm':{w}s}  lines cleared  placements   share  sealed cells, mean")
        for n in names:
            moves = figures.moves_of(data.arms[n]["games"])
            for x in range(5):
                s = [b for a, b in moves if a == x]
                if s:
                    print(f"{n:{w}s}  {x:13d}  {len(s):10d}  {len(s) / len(moves):6.1%}  {np.mean(s):+18.2f}")


def outcomes(data: Data, names: list[str]) -> None:
    w = max(len(n) for n in names)
    for n in names:
        a = data.arms[n]
        plan, execute = a["both"]
        print(f"{n:{w}s}  " + json.dumps({
            "burden": round(a["burden"], 2), "interval": [round(x, 2) for x in a["ci"]["burden"]], "alive": [a["reached"], len(a["games"])],
            "planning": decisions.outcome(plan), "execution": decisions.outcome(execute, waits=True)}))


def _band(b) -> str:
    return f"{b[1]:5.2f} [{b[0]:5.2f}, {b[2]:5.2f}]"


def compare_table(data: Data, names: list[str]) -> None:
    if len(names) < 2:
        raise SystemExit("topout-plot compare: give at least two arms; the first is the one the others are read against")
    ref = names[0]
    for n in names[1:]:
        c = compare.compare(data.arms[ref]["games"], data.arms[n]["games"])
        print(f"{n}  against  {ref}: {c['h']} games a side, {c['r']} resamples; median [5%, 95%]; "
              f"! = cross median outside both self bands")
        print(f"  {'column':18s}  {'overlap cross':21s}  {'self ' + 'ref':>21s}  {'self arm':>21s}   "
              f"{'shift cross':21s}  {'self ref':>21s}  {'self arm':>21s}")
        for k, v in c["columns"].items():
            o = [v[w]["overlap"] for w in ("cross", "self a", "self b")]
            low = min(o[1][0], o[2][0])
            mark_o = "!" if o[0][1] < low else " "
            line = f"  {k:18s}  {_band(o[0])}{mark_o} {_band(o[1]):>21s}  {_band(o[2]):>21s}"
            if v["cross"]["shift"] is not None:
                sh = [v[w]["shift"] for w in ("cross", "self a", "self b")]
                high = max(sh[1][2], sh[2][2])
                mark_s = "!" if sh[0][1] > high else " "
                line += f"   {_band(sh[0])}{mark_s} {_band(sh[1]):>21s}  {_band(sh[2]):>21s}"
            print(line)
        print()


def write(fig, out: Path) -> None:
    if out.suffix == ".html":
        fig.write_html(out, include_plotlyjs=True)
        return
    try:
        fig.write_image(out, scale=2)
    except Exception as e:
        if "chrome" not in f"{type(e).__name__} {e}".lower():
            raise
        raise SystemExit(f"topout-plot: {out.suffix} is drawn by Chrome, and none was found: run `uv run plotly_get_chrome` once, or name "
                         "one in BROWSER_PATH, or write a .html") from None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("kind", choices=("burden", "games", "decisions", "moves", "compare"))
    add_arguments(ap)
    ap.add_argument("--only", action="append", default=[], metavar="NAME", help="an arm, or the start of several arms' names")
    ap.add_argument("-o", "--out", type=Path, help=f"{', '.join(STILL)} or .html")
    ap.add_argument("--table", action="store_true", help="print the numbers")
    ap.add_argument("--show", choices=tuple(figures.SHOW), default="ladders", help="burden: which arms (performance: each model's best)")
    ap.add_argument("--perf", choices=tuple(figures.PERF), default="burden", help="burden and games: the measure (seconds: per piece)")
    ap.add_argument("--columns", type=int, default=3, help="moves: panels to a row")
    ap.add_argument("--by-tokens", nargs="?", const="", metavar="TOKENS,...",
                    help="decisions --table: replies, cut off and nudged by token bin; with tokens (bin edges), one row between each")
    ap.add_argument("--outcomes", action="store_true", help="decisions: an arm in one line of JSON, burden and both phases in a few numbers")
    ap.add_argument("--bare", action="store_true", help="no title or note: for a page that says them itself (www/img)")
    a = ap.parse_args()
    if not (a.out or a.table or a.outcomes):
        ap.error("give -o, --table or both")
    if a.outcomes and a.kind != "decisions":
        ap.error("--outcomes is for decisions")
    if a.kind == "compare" and a.out:
        ap.error("compare is a table: give --table, not -o")
    if a.out and a.out.suffix not in (*STILL, ".html"):
        ap.error(f"-o {a.out}: not {', '.join(STILL)} or .html")
    by_tokens: list[int] | None | bool = False
    if a.by_tokens is not None:
        if not (a.kind == "decisions" and a.table):
            ap.error("--by-tokens is for decisions --table")
        try:
            by_tokens = sorted({decisions.bin_at(int(t)) for t in a.by_tokens.split(",")}) if a.by_tokens else None
        except ValueError as e:
            ap.error(f"--by-tokens: {e}")
    if a.columns < 1:
        ap.error("--columns must be >= 1")
    data = from_arguments(ap, a)
    names = choose(data, a.only)
    if data.skipped:
        print(f"{data.skipped} games still running, skipped")
    if a.table:
        table(a.kind, data, names, by_tokens)
    if a.outcomes:
        outcomes(data, names)
    if a.out:
        write(figure(a.kind, data, names, a.show, a.columns, a.bare, a.perf), a.out)
        print(f"wrote {a.out}")


if __name__ == "__main__":
    main()
