"""topout-explore: an interactive look at games, from every arm down to one decision.

    python topout-explore.py [--dataset DIR] [--arm NAME=PATH[,PATH...] ...] [--port 8050] [--host 127.0.0.1] [--prefix /explorer/]

Contract. Reads finished journals through topout/store.py (games still running are skipped and counted) and serves a web
app until stopped. Writes only its cache (--cache). Every number is computed by the functions the command line scripts
use (topout/ledger.py, topout/decisions.py), and every figure is topout-plot's (topout/figures.py). A game page sends
the browser the game's buttons and checks (store.replay), never the ROM: the page fetches that from PyPI itself.

Four levels, each a click from the last: the arms (performance against tokens, and every game in a table), one arm
(how it decides, its games scrubbed together, its moves), one game (its replay, tokens, damage and boards),
one piece (every reply: thinking, calls, presses). The first level's filter chooses which arms it draws (none chosen is
all): it changes what is drawn, never what a number means. The address holds the whole selection, so a view is a link.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path
from urllib.parse import parse_qs, urlencode

import dash
import numpy as np
import plotly.graph_objects as go
from dash import ALL, ClientsideFunction, Input, Output, State, dcc, html

from topout import store
from topout.data import Data, add_arguments, from_arguments
from topout.decisions import VERBS
from topout.figures import (EXEC, ICON_INK, ICONS, INK, LADDERS, MUTED, NOTES, PLAN, PERF, PHASE, SHOW, VERB_COLORS, burden_figure, drawn, ends, fingerprints, game_figure, moves_figure,
                            moves_scale, ranked, series)


def query(search: str | None) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs((search or "").lstrip("?")).items()}


PREFIX = "/"                           # where the app is mounted (--prefix); every link starts with it


def link(**q) -> str:
    q = {k: v for k, v in q.items() if v not in (None, "")}
    return PREFIX + "?" + urlencode(q, safe="~") if q else PREFIX


def search_of(href: str) -> str:
    """The query part of a link, for a callback that sets the address's search."""
    return href[len(PREFIX):]


MOST = 4                               # arms side by side


class Nav:
    """The first page's choices (which arms, which view, which measure), read from the address and carried by every link
    from it. An empty filter is every arm."""

    def __init__(self, data: "Data", q: dict[str, str], narrow: bool = False):
        self.narrow = narrow                          # a phone-sized window: the figures are laid out for it
        self.all = list(data.arms)
        named = set(q.get("only", "").split("~"))
        self.picked = [n for n in self.all if n in named]
        self.names = self.picked or self.all
        self.show = q["show"] if q.get("show") in SHOW else "performance"
        self.perf = q["perf"] if q.get("perf") in PERF else "burden"

    def to(self, picked: list[str] | None = None, show: str | None = None, perf: str | None = None, **q) -> str:
        picked, show, perf = self.picked if picked is None else picked, show or self.show, perf or self.perf
        chosen = set(picked)
        return link(**q, only="~".join(n for n in self.all if n in chosen),
                    show=show if show != "performance" else None, perf=perf if perf != "burden" else None)


def nums(*pairs):
    return html.Div([html.Div([str(v), html.Span(k)]) for k, v in pairs], className="nums")


def segments(id: str, options: dict[str, str], value: str):
    """A segmented control: a radio whose labels are the segments (style.css, .segments)."""
    return dcc.RadioItems([{"label": v, "value": k} for k, v in options.items()], value, id=id, inline=True, className="segments")


def card(title, note, *body):
    return html.Div([html.H2(title), html.P(note), *body], className="card")


def crumbs(*parts):
    """(text, href or None) from the top level down."""
    out = []
    for i, (text, href) in enumerate(parts):
        out += ([" / "] if i else []) + [dcc.Link(text, href=href) if href else html.B(text)]
    return html.Div(out, className="crumbs")


def graph(figure: go.Figure, **kw):
    """A graph whose box is the figure's own height (a flexible box would collapse it)."""
    return dcc.Graph(figure=figure, config=NOBAR, style={"height": figure.layout.height}, **kw)


PHONE_WIDTH, PHONE_FROM = 950, 8000      # a phone draws the burden plot this wide (8k to 128k in view), opened at 8k


def burden_plot(data: Data, names: list[str], nav: "Nav"):
    """The burden plot. A phone gets the desktop figure, labels and all, in a panel that scrolls sideways, opened at about
    8k tokens per piece: without its labels the plot is only dots."""
    if not nav.narrow:
        return graph(burden_figure(data, names, nav.show, False, nav.perf), id={"kind": "to-arm", "i": 0})
    fig = burden_figure(data, names, nav.show, False, nav.perf, PHONE_WIDTH)
    fig.update_layout(width=PHONE_WIDTH, dragmode=False)
    fig.update_xaxes(fixedrange=True)
    fig.update_yaxes(fixedrange=True)
    (x0, x1), m = fig.layout.xaxis.range, fig.layout.margin
    left = m.l + (np.log10(PHONE_FROM) - x0) / (x1 - x0) * (PHONE_WIDTH - m.l - m.r) - 8
    return html.Div([html.P("Swipe sideways for cheaper and costlier models.", className="steer"),
                     html.Div(graph(fig, id={"kind": "to-arm", "i": 0}), className="sideways", id="burden-scroll"),
                     dcc.Store(id="burden-left", data=max(0, round(left))), html.Span(id="burden-sink")])


def wide_graph(figure: go.Figure, nav: "Nav"):
    """A figure that needs its width: on a phone it scrolls sideways inside its card."""
    if not nav.narrow:
        return graph(figure)
    figure.update_layout(width=960, dragmode=False)
    figure.update_xaxes(fixedrange=True)
    figure.update_yaxes(fixedrange=True)
    return html.Div([html.P("Swipe sideways. These read best on a larger screen, where the columns line up in one view.", className="steer"),
                     html.Div(graph(figure), className="sideways")])


def readable(text: str) -> str:
    """The model's words, without the encoded blocks an Anthropic proxy appends to carry signed thinking between turns."""
    return re.sub(r"\s*\[anthropic-blocks:[^\]]*\]", "", text)


NOBAR = {"displayModeBar": False, "responsive": True}


def games_table(data: Data, nav: Nav, names: list[str]):
    """Every game of these arms (on the first page, the arms its plot draws), best arm first on the chosen measure: a row per arm, its games as marks on one scale for
    every arm loaded (right is better), and its totals."""
    perf = nav.perf
    label, _, _, fmt = PERF[perf]
    worst, best = ends(data, perf)
    at = lambda v: f"{100 * min(1, max(0, (v - worst) / ((best - worst) or 1))):.2f}%"
    rng = np.random.default_rng(0)
    end = lambda v: f"{v:,.0f}" if v >= 100 or v == int(v) else f"{v:.2g}"

    def strip(n):
        a = data.arms[n]
        marks = [dcc.Link("", className="end" if g["survived"] else "out", href=nav.to(arm=n, game=g["key"]),
                          title=f"game {g['key']}: {label} {g[perf]:{fmt}}, {'alive' if g['survived'] else f'out at piece {len(g['pieces'])}'}",
                          style={"left": at(g[perf]), "top": f"{50 + rng.uniform(-22, 22):.0f}%"}) for g in a["games"]]
        return html.Div([html.I(style={"left": at(a[perf])}, title=f"mean {a[perf]:{fmt}}"), *marks], className="strip")

    cols = [("burden", "burden", ".2f"), ("score", "score", ",.0f"), ("seconds", "s / piece", ".2f")]
    scale = html.Div([html.Span(end(worst)), html.B(f"{label}, each game"), html.Span(end(best))], className="scale")
    first = (lambda n: [html.Td([dcc.Link(n, href=nav.to(arm=n)), strip(n)], className="arm")]) if nav.narrow else \
        (lambda n: [html.Td(dcc.Link(n, href=nav.to(arm=n)), className="arm"), html.Td(strip(n))])
    head = html.Tr([*([html.Th(["arm", scale])] if nav.narrow else [html.Th("arm"), html.Th(scale)]),
                    *[html.Th(t, className="n" + (" on" if k == perf else "")) for k, t, _ in cols],
                    html.Th("tokens", className="n", title="completion tokens per piece, mean"),
                    html.Th("pieces", className="n"), *[html.Th(f"{k}×", className="n c", title=f"clears of {k} line{'s' * (k > 1)}") for k in (1, 2, 3, 4)]])
    rows = [html.Tr([*first(n),
                     *[html.Td(f"{data.arms[n][k]:{f}}", className="n" + (" on" if k == perf else "")) for k, _, f in cols],
                     html.Td(f"{data.arms[n]['mean'] / 1000:.1f}k", className="n"),
                     html.Td(f"{data.arms[n]['pieces']:,}", className="n"), *[html.Td(f"{c:,}", className="n c") for c in data.arms[n]["clears"]]])
            for n in ranked(data, names, perf)]
    return [html.P("Swipe sideways for the totals.", className="steer") if nav.narrow else None,
            html.Div(html.Table([html.Thead(head), html.Tbody(rows)], className="games" + (" narrow" if nav.narrow else "")), className="sideways")]


def legend():
    """The table's marks, drawn as they are in it."""
    return html.Div([html.Span([html.I(className="end"), "alive"]), html.Span([html.I(className="out"), "topped out"]),
                     html.Span([html.I(className="mean"), "the arm's mean"]), html.Span("×: lines cleared at once")], className="legend")


def overview(data: Data, nav: Nav):
    names = nav.names
    title, note = NOTES[nav.perf]
    k = len(set(series(data, names, "ladders").values()))
    if nav.show == "ladders" and k > LADDERS:
        plot = html.P(f"{k} ladders are in the filter; every arm draws at most {LADDERS} so each keeps its own colour. "
                      "Narrow the filter, or choose another view.", className="refuse")
    else:
        plot = burden_plot(data, names, nav)
    return [
        dcc.Link(f"Compare these {len(names)} side by side", href=nav.to(arm=names[0], vs="~".join(names[1:])), className="btn go")
        if 2 <= len(nav.picked) <= MOST else None,
        card(title, f"{note} " + ("Tap any point to see it." if nav.narrow else "Hover or click any point to dive deeper."),
             html.Div([segments("perf", {k: v[0] for k, v in PERF.items()}, nav.perf), segments("show", SHOW, nav.show),
                       html.Span(NOTES[nav.show], className="note")], className="ctl"),
             plot),
        card(NOTES["games"][0], f"Arms best first by {PERF[nav.perf][0]}. " + ("Tap a name, or a game to see it." if nav.narrow else "Click a name or a game."), legend(), *games_table(data, nav, drawn(data, names, nav.show, nav.perf)))]


def decision_note():
    """Decision Style's lead: the two phases in their colours, and the two ways a turn goes wrong."""
    c = lambda text, color: html.B(text, style={"color": color})
    return html.P([c("Planning", PLAN), " up, ", c("execution", EXEC), " down. ", html.B("Truncated"), ": out of room, so wait was "
                   "pressed. ", html.B("Nudged"), ": a reply with no tool call."])


def arm_view(data: Data, nav: Nav, name: str, vs: list[str]):
    """One arm, or up to MOST of them side by side on one scrubber and one scale."""
    names = list(dict.fromkeys([name, *vs]))[:MOST]
    arms = [data.arms[n] for n in names]
    several = len(names) > 1
    payload = {"arms": [{"games": [dict(boards=[p["board"] for p in g["pieces"]], lines=[p["lines"] for p in g["pieces"]],
                                        survived=g["survived"]) for g in a["games"]]} for a in arms]}
    size = 50 if several or nav.narrow else 80
    scale = moves_scale([a["games"] for a in arms])

    def column(j, n, a):
        boards = [dcc.Link([html.Canvas(id=f"b-{j}-{i}", width=size, height=2 * size), html.Span(id=f"t-{j}-{i}")], id=f"g-{j}-{i}",
                           href=nav.to(arm=n, game=g["key"])) for i, g in enumerate(a["games"])]
        return boards, graph(moves_figure(a["games"], scale, nav.narrow)), \
            nums(("burden", f"{a['burden']:.2f}"), ("95% interval", f"{a['ci']['burden'][0]:.2f} to {a['ci']['burden'][1]:.2f}"),
                 ("tokens per piece", f"{a['mean']:,.0f}"),
                 ("alive", f"{a['reached']} of {len(a['games'])}"))
    cols = [column(j, n, a) for j, (n, a) in enumerate(zip(names, arms))]
    others = [n for n in data.arms if n != name]
    head = [crumbs(("All arms", nav.to()), (" vs ".join(names), None)),
            html.Div([html.Span("compare with"), dcc.Dropdown(others, names[1:], id="vs", multi=True, placeholder="another arm")], className="versus")]
    ctl = html.Div([html.Button("Play", id="play", className="btn"), html.B(id="k-label"),
                    html.Div(dcc.Slider(1, data.turns, 1, value=min(40, data.turns), id="k", marks=None, updatemode="drag"), className="grow"),
                    dcc.Store(id="arm-data", data=payload), dcc.Interval(id="tick", interval=200, disabled=True)], className="ctl scrub")
    about = ("Every game at the same piece, best burden first. Orange cells are sealed. Faded games have ended. Click one.")
    moves = NOTES["moves"][1]
    how = html.Div([html.H2("Decision Style"), decision_note(),
                    html.Div([html.Span([html.I(ICONS[v], style={"background": c, "color": ICON_INK[v]}), v], className="key")
                              for v, c in zip(VERBS, VERB_COLORS)], className="keys"),
                    wide_graph(fingerprints(data, names), nav)], className="card")
    if not several:
        boards, mv, numbers = cols[0]
        return head + [html.Div(numbers, className="card"), how,
                       html.Div([html.H2("All games"), html.P(about), ctl, html.Div(boards, className="boards" + (" small" if nav.narrow else ""))], className="card"),
                       card(NOTES["moves"][0], moves, mv)]
    title = lambda n, j: html.H2(dcc.Link(n, href=nav.to(arm=n)))
    side = lambda cells: html.Div([html.Div([title(n, j), *([c] if not isinstance(c, list) else c)], className="card")
                                   for j, (n, c) in enumerate(zip(names, cells))], className=f"side n{len(names)}")
    return head + [
        html.P("Arms are stacked here; a larger screen puts them beside each other.", className="steer") if nav.narrow else None,
        side([c[2] for c in cols]),
        card(NOTES["games"][0], f"Best first by {PERF[nav.perf][0]}. " + ("Tap a game to see it." if nav.narrow else "Click a game."), legend(), *games_table(data, nav, names)), how,
        html.Div([html.P(about), ctl], className="card stick"),
        side([html.Div(c[0], className="boards small") for c in cols]),
        html.P(moves + " One scale for all.", className="note"), side([c[1] for c in cols])]


def timeline(g: dict, narrow: bool):
    """The game's tokens and damage, piece by piece, laid out as the replay's seek bar: no zoom, so a drag seeks."""
    fig = game_figure(g, narrow)
    fig.update_layout(height=380 if narrow else 404, dragmode=False, margin=dict(t=8, r=8))
    fig.update_xaxes(fixedrange=True)
    fig.update_yaxes(fixedrange=True)
    return fig


def chart_key():
    """The seek bar's marks, as drawn on it."""
    sw = lambda color, text: html.Span([html.I(style={"background": color}), text])
    gl = lambda glyph, color, text: html.Span([html.B(glyph, style={"color": color}), text])
    return html.Div([sw(PLAN, "planning tokens"), sw(EXEC, "execution tokens"), gl("×", INK, "truncated"), gl("▼", "#c0392b", "nudged"),
                     html.Span("below:", className="gap"), sw(EXEC, "dead rows"), sw("#9ec5f4", "live rows"),
                     html.Span("Drag across it to seek.", className="gap")], className="legend key2")


def game_view(data: Data, nav: Nav, name: str, key: str):
    games = data.arms[name]["games"]
    g = data.arms[name]["by_key"][key]
    i = games.index(g)
    step = [dcc.Link(t, href=nav.to(arm=name, game=games[j]["key"]), className="btn") for t, j in (("Better game", i - 1), ("Worse game", i + 1)) if 0 <= j < len(games)]
    boards = [dcc.Link([html.Canvas(id=f"p-{p['piece']}", width=60, height=120), f"{p['piece']} {p['name']}"],
                       href=nav.to(arm=name, game=key, piece=p["piece"])) for p in g["pieces"]]
    return [
        crumbs(("All arms", nav.to()), (name, nav.to(arm=name)), (f"game {key}", None)), html.Div(step, className="ctl"),
        html.Div(nums(("burden", f"{g['burden']:.2f}"), ("pieces", len(g["pieces"])), ("lines", g["lines"]),
                      ("end", "alive" if g["survived"] else "topped out"),
                      ("truncated", sum(p["truncated"] for p in g["pieces"])), ("nudged", sum(p["nudged"] for p in g["pieces"])),
                      ("score", f"{g['score']:,}"), ("seconds per piece", f"{g['seconds']:.2f}")), className="card"),
        html.Div([html.H2("Replay"),
                  html.P("Played back from the journal, with verification.", id="v-note"),
                  html.Div([html.Div(id="video"),                # boards.js puts a fresh canvas in it for each game: one can be handed to a worker only once
                            html.Div([html.Div([html.Button("Play", id="v-play", className="btn", disabled=True),
                                                *[html.Button(f"{x}×", className="btn v-speed" + (" on" if x == 1 else ""), **{"data-speed": x}) for x in (1, 2, 4)],
                                                html.B(id="v-label"), html.A(id="v-open", href="#")], className="ctl"),
                                      chart_key(), html.Div(graph(timeline(g, nav.narrow)), className="game-fig")], className="v-side")], className="player"),
                  dcc.Store(id="replay-data", data=store.replay(Path(g["path"]))), html.Span(id="video-sink")], className="card"),
        card("Every board", "As each piece spawned. Click one.", html.Div(boards, className="boards" + (" small" if nav.narrow else "")),
             dcc.Store(id="boards-data", data=[[f"p-{p['piece']}", p["board"]] for p in g["pieces"]]), html.Span(id="boards-sink"))]


def piece_view(data: Data, nav: Nav, name: str, key: str, number: int):
    g = data.arms[name]["by_key"][key]
    ps = g["pieces"]
    at = next((i for i, p in enumerate(ps) if p["piece"] == number), None)
    if at is None:
        raise KeyError(number)
    p, draw, body = ps[at], [], []
    after = ps[at + 1] if at + 1 < len(ps) else None
    for j, r in enumerate(store.replies(Path(g["path"]), number)):
        r |= {"reasoning": readable(r["reasoning"]), "content": readable(r["content"])}
        tags = [html.Span(t, className="tag bad" if bad else "tag") for t, bad in (
            (f"{PHASE[r['phase']]}", False), (f"{r['tokens']:,} tokens", False),
            (f"restarted: {r['reset']}", False) if r["reset"] and r["reset"] != "new piece" else (None, False),
            (f"truncated ({r['reason'] or 'cut off'})" if r["kind"] == "capped" else None, True),
            ("nudged: no tool call" if r["nudged"] else None, True)) if t]
        strip = []
        for m, q in enumerate(r["presses"]):
            cid = f"r-{j}-{m}"
            draw.append([cid, q["board"].replace("\n", "")])
            strip.append(html.Div([html.Canvas(id=cid, width=60, height=120), f"{q['action']}" + (" (truncated)" if q["truncated"] else "")],
                                  style={"fontSize": 11, "textAlign": "center", "color": MUTED}))
        body.append(html.Div([
            html.Div(tags), html.Div(["calls: ", html.Code(" ".join(r["calls"]) or "none")]),
            html.Div(strip, className="boards") if strip else None,
            html.Details([html.Summary(f"thinking ({len(r['reasoning']):,} characters)"), html.Pre(r["reasoning"])], open=j == 0) if r["reasoning"] else None,
            html.Details([html.Summary("said"), html.Pre(r["content"])]) if r["content"].strip() else None],
            className="reply" + (" x" if r["phase"] else "")))
    draw.append(["before", p["board"]])
    pair = [html.Div([html.Canvas(id="before", width=140, height=280, className="big"), html.Div("as it spawned")])]
    if after:
        draw.append(["after", after["board"]])
        pair.append(html.Div([html.Canvas(id="after", width=140, height=280, className="big"), html.Div("as the next one spawned")]))
    step = [dcc.Link(t, href=nav.to(arm=name, game=key, piece=ps[j]["piece"]), className="btn")
            for t, j in (("Previous piece", at - 1), ("Next piece", at + 1)) if 0 <= j < len(ps)]
    seal = "not read (overlap or last piece)" if p["sealing"] is None else f"{p['sealing']:+d}"
    return [
        crumbs(("All arms", nav.to()), (name, nav.to(arm=name)), (f"game {key}", nav.to(arm=name, game=key)), (f"piece {number} ({p['name']})", None)),
        html.Div(step, className="ctl"),
        html.Div([nums(("lines cleared", p["cleared"]), ("sealed cells", seal), ("planning tokens", f"{p['tokens'][0]:,}"),
                       ("execution tokens", f"{p['tokens'][1]:,}"), ("replies", sum(p["replies"])), ("presses", len(p["presses"]))),
                  html.Div(pair, className="pair")], className="card"),
        html.Div([html.H2("Its replies"), html.P("Blue: planning. Orange: execution. Boards are what it was shown before each press; grey is the falling piece."),
                  *body, dcc.Store(id="boards-data", data=draw), html.Span(id="boards-sink")], className="card")]


def build(data: Data, prefix: str = "/") -> dash.Dash:
    """The app, mounted at prefix ("/explorer/": its pages, callbacks and assets all live under it, so a proxy passes the
    path through unchanged)."""
    global PREFIX
    PREFIX = "/" + prefix.strip("/") + "/" if prefix.strip("/") else "/"
    app = dash.Dash(__name__, title="Topout Explorer", url_base_pathname=PREFIX, suppress_callback_exceptions=True, update_title=None,
                    meta_tags=[{"name": "viewport", "content": "width=device-width, initial-scale=1"}],
                    assets_folder=str(Path(__file__).parent / "topout" / "explore_assets"),
                    assets_path_ignore=["^nes$"])               # the emulator: loaded by the game page's player, not every page
    pick = dcc.Dropdown([{"label": n, "value": n} for n in data.arms], [], id="pick", multi=True, placeholder="All arms. Type to filter.")
    choice = html.Div([pick, html.Span(f"{data.skipped} games still running, not shown") if data.skipped else None], id="filter")
    app.layout = html.Div([dcc.Location(id="url", refresh="callback-nav"), dcc.Store(id="narrow"), dcc.Store(id="peek-data"),
                           html.Div(id="peek", hidden=True), html.Span(id="peek-sink"),
                           html.Div(dcc.Link("Topout Explorer", href=PREFIX), id="bar"), choice, html.Div(id="main")], id="app")

    # the address is the only state: the filter shows it (on the first level only), and changing the filter changes it
    @app.callback(Output("pick", "value"), Output("filter", "hidden"), Input("url", "search"), State("pick", "value"))
    def show_choice(search, now):
        q = query(search)
        picked = Nav(data, q).picked
        return dash.no_update if picked == (now or []) else picked, "arm" in q

    @app.callback(Output("url", "search"), Input("pick", "value"), State("url", "search"), prevent_initial_call=True)
    def choose(value, search):
        nav = Nav(data, query(search))
        picked = [n for n in nav.all if n in set(value or [])]
        return dash.no_update if picked == nav.picked else search_of(nav.to(picked))

    @app.callback(Output("main", "children"), Input("url", "search"), Input("narrow", "data"))
    def show(search, narrow):
        if narrow is None:                                       # the window's size is not known yet
            return dash.no_update
        q = query(search)
        nav = Nav(data, q, narrow)
        try:
            if "piece" in q:
                return piece_view(data, nav, q["arm"], q["game"], int(q["piece"]))
            if "game" in q:
                return game_view(data, nav, q["arm"], q["game"])
            if "arm" in q:
                return arm_view(data, nav, q["arm"], [n for n in q.get("vs", "").split("~") if n])
        except (KeyError, ValueError):
            return html.Div(["Nothing at this address: ", dcc.Link("all arms", href=PREFIX)], className="card")
        return overview(data, nav)

    @app.callback(Output("url", "search", allow_duplicate=True), Input("vs", "value"), State("url", "search"), prevent_initial_call=True)
    def versus(value, search):
        q = query(search)
        if "arm" not in q or "~".join(value or []) == q.get("vs", ""):
            return dash.no_update
        return search_of(Nav(data, q).to(arm=q["arm"], vs="~".join((value or [])[:MOST - 1])))

    @app.callback(Output("url", "search", allow_duplicate=True), Input("show", "value"), Input("perf", "value"),
                  State("url", "search"), prevent_initial_call=True)
    def toggles(show, perf, search):
        nav = Nav(data, query(search))
        return dash.no_update if (nav.show, nav.perf) == (show, perf) else search_of(nav.to(show=show, perf=perf))

    @app.callback(Output("url", "search", allow_duplicate=True), Output("peek-data", "data"), Input({"kind": "to-arm", "i": ALL}, "clickData"),
                  State("url", "search"), State("narrow", "data"), prevent_initial_call=True)
    def click(_arm, search, narrow):
        """A click on a point opens its arm. On a phone a tap is the only hover there is, so it peeks instead: the arm's
        numbers in a bar, and a button that opens it."""
        t, hit = dash.ctx.triggered_id, dash.ctx.triggered[0]["value"]
        if not t or not hit or (c := hit["points"][0].get("customdata")) is None:
            return dash.no_update, dash.no_update
        nav = Nav(data, query(search))
        if not narrow:
            return search_of(nav.to(arm=c)), dash.no_update
        a = data.arms[c]
        label, _, _, fmt = PERF[nav.perf]
        lo, hi = a["ci"][nav.perf]
        return dash.no_update, {"title": c, "href": nav.to(arm=c),
                                "text": f"{label} {a[nav.perf]:{fmt}} [{lo:{fmt}}, {hi:{fmt}}] · {a['mean'] / 1000:.1f}k tokens per piece · "
                                        f"{a['reached']} of {len(a['games'])} alive"}

    js = lambda f: ClientsideFunction("topout", f)
    app.clientside_callback(js("arm"), Output("k-label", "children"), Input("k", "value"), Input("arm-data", "data"))
    app.clientside_callback(js("toggle"), Output("tick", "disabled"), Output("play", "children"), Output("k", "value"),
                            Input("play", "n_clicks"), State("tick", "disabled"), State("k", "value"), State("k", "max"))
    app.clientside_callback(js("step"), Output("k", "value", allow_duplicate=True), Output("tick", "disabled", allow_duplicate=True),
                            Output("play", "children", allow_duplicate=True), Input("tick", "n_intervals"), State("k", "value"),
                            State("tick", "disabled"), State("k", "max"), prevent_initial_call=True)
    app.clientside_callback(js("narrow"), Output("narrow", "data"), Input("url", "pathname"))
    app.clientside_callback(js("top"), Output("bar", "title"), Input("url", "search"))
    app.clientside_callback(js("boards"), Output("boards-sink", "children"), Input("boards-data", "data"))
    app.clientside_callback(js("video"), Output("video-sink", "children"), Input("replay-data", "data"))
    app.clientside_callback(js("peek"), Output("peek-sink", "children"), Input("peek-data", "data"))
    app.clientside_callback(js("scrolled"), Output("burden-sink", "children"), Input("burden-left", "data"))
    return app


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    add_arguments(ap)
    ap.add_argument("--host", default="127.0.0.1", help="0.0.0.0 to serve other machines; there is no login")
    ap.add_argument("--port", type=int, default=8050)
    ap.add_argument("--prefix", default="/", help="the path it is mounted at, e.g. /explorer/ behind a proxy that passes the path through")
    a = ap.parse_args()
    data = from_arguments(ap, a)
    games = sum(len(x["games"]) for x in data.arms.values())
    print(f"{len(data.arms)} arms, {games} games" + (f", {data.skipped} still running skipped" if data.skipped else ""), flush=True)
    app = build(data, a.prefix)
    print(f"http://{a.host}:{a.port}{PREFIX}", flush=True)
    from waitress import serve
    serve(app.server, host=a.host, port=a.port, threads=16)


if __name__ == "__main__":
    main()
