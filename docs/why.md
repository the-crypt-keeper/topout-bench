# Why it is like this

Most of what is here replaced something that looked reasonable and was not. This page records what we tried, how it failed,
and what the survivors are protecting. It names arms as examples and quotes no figure that more data would
change; the data has those.

- [The game](#the-game) · [What to measure](#what-to-measure) · [What failed](#what-failed-and-how-we-could-tell) ·
  [Burden](#burden) · [Rows, spawns and moves](#rows-spawns-and-moves) · [Decisions](#decisions) ·
  [The shape of the tools](#the-shape-of-the-tools) · [The dataset](#the-dataset) ·
  [Prior art](#prior-art) · [Rules](#rules-we-hold-ourselves-to) · [Open](#open)

## The game

**The board is text.** We tried screenshots first (an earlier harness, one model, Qwen3.8-27B): it named the falling
piece correctly in 41% of decisions, against 100% from the text board. Vision tested vision.

**One tool per button, nothing forced.** `tool_choice` is `auto`, and arguments-free verbs leave little to get wrong: forcing
is brittle in a different way on each engine. Several calls in one reply run in order, each costing time.

**Thinking is free, moving costs.** The emulator waits for the model, so a slow GPU plays the same game. Every button runs the
game at least 12 frames, a human's reaction time, so a plan has to be executed under gravity.

**A piece is one conversation.** The plan for a piece stays in context while it is steered; the next piece starts clean. That
keeps the context small, makes each piece a fresh draw from the model's policy given its board, and keeps a template that
shows thinking only after the last user turn from hiding it: there is one user turn per piece.

**100 pieces is a budget, not a goal.** It is an arbitrary number, and the headline measure barely depends on it (below).

**No forcing, no fixing the model.** Where a reply has no tool call we press `wait`, say so, and count it. Nothing caps a reply and
nothing is retried: when the model uses the context up, `wait` is pressed and the piece starts a fresh conversation on the board
as it is, on any turn. These are recorded as behaviour, never engineered away.

**One prompt.** Other instruction texts were tried in pre-repo work, on two models, and none did better. The model either knows how to
play or does not.

## What to measure

The questions sit on a grid: *how many arms* against *which level of the game*. The chain runs **models and efforts → games →
pieces → decisions**, and the whole project is choosing the right thing to say in each cell.

| | all arms (a shallow look at everything) | a few arms (a ladder, or model against model) | one arm (deep) |
|---|---|---|---|
| **games** | burden, against what it costs | every game's burden as dots | its games, together |
| **pieces** | – | moves side by side, one scale | its games scrubbed together, its moves |
| **decisions** | fingerprints | fingerprints on one scale | read a piece: board, thinking, presses |
| **the hat it wears** | interactive, or a still image | the same, side by side | interactive only |

The empty cell is real: we have no picture of pieces across *all* arms that says anything ([failed](#what-failed-and-how-we-could-tell)).
"The hat" follows from the cell: a still image compares things, because you cannot compare two moving pictures, and a moving
one explains one thing, because you can stop it on the piece you care about.

## What failed, and how we could tell

**Lines at the end of a game.** Coefficient of variation about 0.74 in our pre-repo work: telling two models 10% apart would
take some 850 games an arm. Worse, a survivor's line count is its final board read backwards (each piece adds 4 cells, each
line removes 10), while a topped-out game's is where it happened to stop. Two different measurements on one axis.

**Lines per turn.** It is exactly `0.4 - filled / (10 x placed)`. For a survivor it is the debris left over, squeezed against
a ceiling; for a top-out it is mostly game length dressed as a rate. Nothing in the number says which regime it is in.

**Survival.** A coin flip against an arbitrary line. Surviving half of sixteen games is compatible with a rate anywhere from 0.28 to
0.72. And it saturates at both ends: many arms never reach the end, and play very differently from one another; two efforts of one model can
reach it equally often and carry clearly different burdens.

**Averages of per-placement changes.** "Sealed cells per placement" looks like a piece-level measure. Add up every change and
you get the final count: it is the end of the game divided by its length. Only where play *lives*, or changes split *by
situation*, escapes that.

**Average dead rows over the pieces that were played.** Our first version of burden. It ranked Qwen3.8 Flash Next *low* above *medium*, though medium plainly plays longer and
better: a game that dies early has no time to look bad.

**A heatmap of dead rows, all arms.** One row per arm, 21 columns. The top rows read; past the good arms it is mush, because
every game starts at the origin and most arms end up everywhere. It shows how its own average was built and little else.

**Anything against piece number.** Trajectory plots, fans, sealing over the first 24 pieces. The play decides which boards a
game sees, so a clock on an axis mixes what a model does with when its game happened to be there. Time returns as motion (the
scrubber), or on one game's own page.

**Pooling a piece's replies.** Planning and execution are different populations; their median lengths differ by anything from several-fold to a hundred-fold. Their average
describes no reply. MiMo's pooled truncation rate looked moderate; it was a large share of planning replies and almost none of
execution.

**A token cap, retries and a special first turn.** Until 2026-11-28 every reply was capped, a reply cut off was sent again up
to three times, and a fresh conversation's first reply could take its own cap and retries. Each of those decides which replies
survive, so what we kept was the part of the planning distribution that fit. For most arms the cap was almost never touched.
For an arm whose planning runs long, the kept replies were a cherry-pick, and its play, its tokens and its decisions were all
measured inside it: somewhere between a little wrong and nonsense, depending on how much of the distribution sat past the cap.
It stayed invisible until an arm's planning median was the cap itself. Now nothing is capped and nothing retried, and the only
wall is the context: a reply cut off with finish_reason "length" ran out of room. Older runs keep their rule (the run record's `on_length` says which), and an arm whose
planning truncation under it is more than a trace is rerun rather than read.

**Counting faults.** A conduct report (capped, refused, stray arguments) read "everything was fine" on arm after arm. Faults
are found when bringing a model up. What tells models apart is *behaviour*: how many calls per reply, which buttons, whether
it waits. Splitting those by phase is what turned them from weak into some of the most telling columns here.

## Burden

> Dead rows averaged over every turn of the game, a turn after the game ended counting as 20.

It fixes the horizon, which repairs the early-death bias: dying is not a way to stop accumulating. Dead rows because they are
what fills a board you cannot clear; live rows sit around 2 to 4 for most play, good and bad, and dead ones are what separate
it.

It has two arbitrary constants, the horizon (100) and the charge for a lost turn (20), so we checked whether they matter:
stopping the clock much earlier, or charging half or half as much again, left the order of the arms almost unchanged (Spearman
rank agreement with the measure as used). Worth repeating when the data has grown. What to know about it all the same:

- **It changes character.** Where games top out it is mostly the charge for lost turns; at the top it is all damage. Ranking
  arms by unplayed turns alone gives nearly the same order, so dead rows mainly add resolution where survival is saturated.
- **It is one number per game**, so an arm's n is its games. But it is a graded random variable, not a coin flip, and carries far
  more than survival does. The intervals resample whole games.
- **Overlapping intervals say nothing.** Intervals apart rule equality out. The comparison is the two sets of dots.

**Tokens are a mean on that plot** though we describe replies by quantiles. The axis is a cost, and the mean times the pieces is
the bill, tail included. The median hid Inkling's 40k budget completely, because the budget only
acts on the tail; the mean showed it. Once nothing was cut (2026-11-28) the two stopped telling different stories, and the
median left the Explorer and `topout-plot`.

**One point per model is a choice between two honest answers**, so the plot offers both, and opens on best performance: one dot
a model reads at a glance. Every arm is a third view, and it draws at most five ladders: past five, colour cannot keep them apart
and the lines tangle, so it asks for a narrower filter instead of drawing something unreadable. Best performance ignores cost. The cost
frontier weighs burden and log tokens alike; there is no right weighting. Both axes scale over every loaded arm, never the
selection, because filtering must not change what a number means.

## Rows, spawns and moves

Cells turned out to be too fine and lines too coarse. **The row is the unit of clearability**: a row with a sealed cell cannot
complete until it is dug out, and every other row can in principle. So a board is three counts that sum to 20 (empty, live,
dead). `filled` is not an axis for this: a tower sealed on one side is full of cells and can clear nothing. Dead rows are what
burden counts.

**The triangle is gone.** It drew every spawn board as a point, live rows against dead, to tell two deaths apart: by seal (dead
rows pile up) and by tower (live rows reach the top). Only the weakest arms die by tower. Nearly every arm dies by seal, so in
practice each triangle was the same vertical stripe: a picture that took a paragraph to explain and then said little.

**Overlapping spawns are kept.** Near a top-out the next piece appears on top of the stack and the text, with one character a
cell, prints `@` over `#`. The code used to notice its count was short and throw the board away. That is ordinary Tetris, not a
data fault: a top-out ends on such a board, so the last board of every lost game was missing. Now they are kept and the piece's cells count as
occupied. No change in sealed cells is read into or out of one, because the falling piece is in that board.

Know what that does. The spawned piece is in the top row, so **every top-out's last board reads as exactly 20 rows, by
construction**. Without the piece those stacks are at or within a row or two of the top, so "a lost game ends at the top" is real and "exactly 20" is not a finding. The rule also
applies to earlier overlapping boards, where the game went on and only some of the four cells were stack; working out
which from the next board is the refinement, not built. Its effect on burden was checked and is negligible.

**Moves keep the cell level**, where row counts cannot see whether damage comes as erosion or catastrophe, and they show it
together with clearing, which is the only way to dig anything out. The numbers on each column are means, because debt is the sum of these changes and the rare
huge one is the point.

## Decisions

- **Mirrored**: planning up, execution down, from one line. Two tables side by side hid the pattern; one figure with the two
  halves facing each other shows it.
- **Shape for tokens, one scale for calls.** One extreme arm flattened every other when tokens shared a scale.
- **Buttons as two strips.** They were mirrored bars first; stacked strips show the mix at a glance.
- **Replies per piece is not split.** A piece has replies; a phase does not. Planning is almost always exactly 1 (in older runs,
  more where truncated plans were retried).
- **Truncated and nudged are part of the profile**, so they are columns. "Start alone" was too, and was dropped: the buttons
  strip already shows it.
- **Truncated is a share of decisions, not replies.** It counts the decisions the model ran out of room for: `wait` pressed
  and a fresh conversation. That is not a reply (its tick repeats the cut reply, or there was none when the conversation was
  refused as too long), so its denominator is the phase's decisions: accepted replies plus truncated ones. It used to be two
  columns, truncated replies and lost decisions, because older runs cut replies at a token cap and sent them again: a cut that
  a retry repaired cost nothing. Under the out-of-room rule (2026-11-28) every cut reply is one lost decision, and the two
  agreed in every game, so one stayed, under the plainer name. Only a refusal could split them, and a refusal is a decision
  lost too. Cut replies still show, black, in the token histogram.

- **A nudge has a length.** The nudged column says how often; it cannot say where. Counting nudged replies in the token
  bins, as cut ones already were, showed arms that lose the call format only in their long planning replies and arms that
  lose it in short execution replies, which one rate per phase had drawn as the same bar. It is a table and not a part of
  the figure: per bin the counts are small, and a share drawn without its count reads as more than it is.
- **One line an arm is a compression of this figure**, not a measure of its own (`decisions --outcomes`). Tokens per piece, as a
  mean or as quantiles, was tried for it first: it adds planning to execution, and a few pieces that ran out of room can
  hold much of the total. Per phase, tokens are quantiles, and calls and buttons are the one share each that separates how arms steer.

## Two arms, column by column

Two arms' fingerprints can look alike by eye and differ, or look a little different and be two draws of one player. Overlapping
intervals say nothing (rule 5), and a test that two means differ answers a question nobody asked: a quantisation or an engine
changes a distribution, not a mean. So `topout-plot compare` puts a number on how alike the distributions are, and a second
number on how alike they would be if they were one arm.

- **Overlap**: the sum over a column's bins of the smaller share, the area two histograms have in common. 1 is the same
  histogram. It is the decisions figure's own columns and bins, and the moves figure's (lines cleared, sealed cells) cells.
- **Shift**: how far mass has to move to turn one sample into the other (Wasserstein-1), on the column's own ordered axis.
  Tokens are on log2, so it reads in doublings, as the figure's axis does. Buttons have no order, so no shift.
- **Against the arm itself.** Both depend on sample size: fewer games overlap less by chance alone. So two arms are read at
  matched size (half the smaller arm's games a side, many times over), and each arm's games split in two halves give the band
  that two samples of one player fall in. The cross band is read against the self bands.
- **Games are resampled, never decisions**: a game's decisions share its boards and are not independent draws.
- **A control says what a difference looks like.** One effort rung of the same model changes what it writes and how it plays,
  and moves its columns far outside the self bands, moves included. A change that keeps its columns inside them is one these
  games cannot see.
- It says whether, column by column, the games can tell two arms apart; not why, and not which is better.

## Score and seconds

Flat numbers per game (score per piece, presses per piece, frames per piece) each said something and none read: a column
in a table of 500 games. What reads is performance against tokens per piece, so score and time became other performance
axes on the burden plot, one switch, the same arms and ladders.

The game keeps a score, and it is worth knowing what it is before reading it. NES Tetris pays 40, 100, 300 or 1200 points
for clearing one, two, three or four lines at once, times the level plus one (the level is the lines cleared over ten, so
in 100 pieces it reaches 4 at most), and 1 to 3 points when Down is held as a piece lands. Nothing else: no time, no holes.
Rebuilt from the journals, that accounts for every point of every game.

- **Score is the game's final score.** Per line, a four-line clear pays 7.5 times a single; a double barely more. So it says
  whether an arm builds for big clears, which burden does not, and a game that topped out stopped scoring, as burden
  charges it for the turns it never played. It is convex where burden is not: it spreads the arms at the top apart and
  presses the rest towards zero, where burden still separates them. The points for holding Down stay in; they are most of
  the score only where the score is near zero.
- **Seconds is game time per piece** (frames / 60). Thinking costs none: every button costs the lag, a constant we chose,
  and `wait` costs a row of gravity, so it is presses and waits in our units. It is per piece, so a short game is not a fast
  one. It does not rise with effort and does not follow burden: an arm that plays badly can be quick (Gemma 4 31B), and
  ladders that wait more as they think more get slower. Read it as how an arm steers beside how well it plays.
- **Not score per frame.** It divides one by the other and mixes how an arm plays with how long it takes. Kept apart, each
  says one thing.

## The shape of the tools

**One figure library.** The static scripts used matplotlib and the Explorer Plotly, and the Explorer's were better. Now every
figure is in `topout/figures.py`, and the Explorer and `topout-plot` both call it. A fix to one is a fix to both, and a number in
the app cannot disagree with the same number in an image. The price is that writing an image needs a Chrome.

**An app, because pictures crowd.** A static image shows everything at once, so it worsens as data grows. The Explorer makes
*selection* the control. The filter changes **what is drawn, never what a number means**: burden of "only the pieces that sealed
something" would not be burden, and we held off piece search partly for that reason.

**A filter, not a checklist.** A box per arm became a wall to scan as arms arrived. A typed filter finds a model or an arm by
name, and an empty filter is every arm, so the first page needs no choosing at all.

**Every game is a table.** Columns of dots by arm could not be sorted and said nothing beside burden. Rows can: they sort by the
measure chosen, each keeps its games as a strip on one shared scale, and the totals (pieces, clears by size) sit next to them.

**A backend with a local copy and a cache.** The journals are far too big to stream to a browser, and a static page could not read
your own runs. So there is a server, on your dataset. Numbers and boards are digested and cached; a model's words are read from
its journal when you open that piece. Nothing derived is published: pieces recompute in seconds.

**The address is the state.** Filter, view, arm, game and piece are all in it. The filter is drawn *from* the address, and
changing the filter changes the address, so reload, Back and a pasted link all work. Choosing used to fight itself when two
things held the state; and Dash's address component reloads the page on every change unless told not to
(`refresh="callback-nav"`).

**The game, played in the browser.** A journal holds every frame's buttons, so a game can be played again rather than
recorded. The browser runs nes-py itself, compiled to WebAssembly: the same emulator that played it, so a game replays
exactly, and the few lines of gym-tetris's start-up it needs are ported and checked, at every tick, against the journal.
A disagreement stops the replay there, as topout-video refuses to render. Python in the browser (Pyodide) was the other road:
the same code, at tens of MB and a custom build. The ROM is the one rule that shaped it: we do not serve it, so the page fetches
gym-tetris's wheel from PyPI and checks the ROM inside. A ROM a viewer supplied could replay differently and teach nothing.
The emulator is accurate, not fast (about ten times game speed), so it checks ahead of the playback in a worker and saves its
state every second of game time; a seek is instant behind the check and waits ahead of it.

**Off the shelf where it exists.** Dash and Plotly give hover, clicks and linked plots; waitress serves several browsers at
once. Only the boards are ours, on canvas.

**Colour only where it can be told apart.** On the burden plot every pair of dots can sit next to every other, so a
palette has to separate all pairs, not just neighbours. Of the eight categorical hues, four clear the colour-blind and
normal-vision floors on every pair; a fifth clears them only with the direct labels the plot already has; at six two of them
are indistinguishable to someone with protanopia. So five series or fewer get a colour each, in a fixed order, and more stay
one colour. Colour follows draw order, so dropping a ladder can repaint the others; that is the price of five slots.

**Phones get their own figures**, not a shrunken page, with a line saying when a larger screen is better.

**No facts about models in code.** Labels and ladders were guessed from names in the scripts; that broke the day Inkling needed
two ladders. The guess still exists, once, when publishing seeds `index.json`, and then a person owns it.

**The player only plays.** It writes what happened and computes no statistic, so every question can be asked again later of games
already played. Scripts that answered a question nobody asked were deleted.

**Videos are for one game at a time.** They are the only place real motion shows, and they are slow, so they come after a game
has been chosen for a reason.

## The dataset

**Raw journals, gzipped, one per game.** Not Parquet (needed only by the Hub's viewer, which is off), not a derived table (a
question we had not thought of would need the raw data anyway), not archives (nothing to share between games). gzip rather
than zstd costs about a third more than zstd's best and needs no dependency. Ids are hashes of the run and path, because a game's
index repeats across runs.

**No provenance in it.** A journal holds the served name, the settings and what happened. What hardware and engine produced it
means a lot to a lab with hundreds of recipes and nothing to someone trying one model.

**Every game has a sampler name, and only finished games are published.** Arms from before that were left out rather than patched in by
hand, except one whose name could be established exactly.

## Prior art

**Dead rows are a known feature with one word changed.** "Rows with holes" is one of the features Thiery & Scherrer's BCTS
(ICGA Journal, 2009) added to Dellacherie's six (reported by Fahey, 2003), with "a hole is an empty cell covered by a full
cell". Their tuned controller gives it the heaviest weight of all its features, and later tunings of the same set do too
(Gabillon, Ghavamzadeh & Scherrer, NIPS 2013, Table 2). A dead row is that feature with *hole* meaning sealed instead of
covered.

**Those papers play a simpler game.** A move there is a rotation and a column, then a straight drop: at most 32 actions a
piece, with no slides, tucks or spins. Thiery & Scherrer say so themselves: under this simplification "it becomes impossible
to fill a 'hole' by letting the current piece fall and then moving it horizontally", which they set aside because controllers
of the day did not exploit it either. In that game a covered cell can never be filled, so "covered" means "unfillable", and
their hole is the right one. NES Tetris lets a piece slide under an overhang, so a
covered cell beside an open column is not dead. The flood carries their meaning into our game. Allowed to move only down, it
counts exactly their holes; allowed left and right as well, it follows slides.

**The NES engines know about tucks but count holes the old way, or locally.**
- meatfighter's NES AIs (2014, 2018) search every reachable placement, slides and spins included, yet count a hole as any
  empty cell under a filled one.
- StackRabbit tells true holes from tuck setups by fixed patterns next to the surface, graded by how many pieces each takes to
  fix. Its "guaranteed burns" (rows with holes, plus covered well cells) is the nearest thing to dead rows there.
- Cold Clear, a guideline bot, splits covered cells into cavities and overhangs by a test within two columns.

We found no one who defines a hole as whatever a flood from the top, moving down and sideways and never up, does not reach.
The flood is global, so it follows side paths of any length, which the local tests do not.

**Those features pick a bot's next move; burden grades a player.** In all of the above, holes are evaluator features and play
is scored by lines cleared. Dead rows averaged over a fixed horizon, with a lost turn charged as a full board, measure a
player's whole game. We found nothing that does this. LLM Tetris benchmarks score pieces placed and lines (lmgame-Bench), or
have the model write a scoring function (TetrisBench); neither measures the board.

**The flood is an approximation, and stays one.** It asks whether a 1x1 cell could slide somewhere, not whether a real piece
could, under gravity, at 12 frames a press. It aims at the play that actually happens, and at the edges it is fuzzy both ways:
- It counts some cells open that no piece will fill: a one-wide pocket no tetromino fits, or a side path too long to travel
  before the piece locks.
- It may count some cells sealed that a piece could fill: for example, a rotation that fills a sealed cell.

Taking the fuzz out means a reachability search per piece and rotation on every board, which is what StackRabbit and
meatfighter run to choose one move. We decline it: the evaluation has to stay cheap enough to replay thousands of games on
commodity hardware. Even the best NES engine gets tucks imperfect (StackRabbit misses double tucks), so a search would move
the edges, not remove them.

Sources:
- Thiery & Scherrer, *Building Controllers for Tetris*, ICGA Journal 32(1), 2009: https://hal.archives-ouvertes.fr/inria-00418954
- Gabillon, Ghavamzadeh & Scherrer, *Approximate Dynamic Programming Finally Performs Well in the Game of Tetris*, NIPS 2013
- Algorta & Şimşek, *The Game of Tetris in Machine Learning*, arXiv 1905.01652
- Fahey, *Tetris AI* (2003), colinfahey.com, for Dellacherie's evaluator
- meatfighter.com: *Applying Artificial Intelligence to Nintendo Tetris* (2014), *Nintendo Tetris AI Revisited* (2018)
- StackRabbit, github.com/GregoryCannon/StackRabbit (`src/backend/move_result.cpp`, `eval.cpp`)
- Cold Clear, github.com/MinusKelvin/cold-clear (`bot/src/evaluation/standard.rs`)
- lmgame-Bench, arXiv 2505.15146; TetrisBench (a16z, 2026)

## Rules we hold ourselves to

1. **Never pool what is not one population**: survivors with top-outs, planning with execution, boards across arms on different
   scales.
2. **No clock on an axis** across games.
3. **Filtering changes what is drawn, never what a number means.** Scales and corners come from everything loaded.
4. **Same scale for anything placed side by side.**
5. **Compare distributions, not overlapping intervals.**
6. **A cost is a mean; a description is quantiles.**
7. **Say what a figure does not show.** In the caption if possible.
8. **A view nobody reads is deleted.** Git keeps it.
9. **Show it before judging it.** Several ideas here were argued about for a day and settled in a minute by a rough plot of the
   real data.
10. **Check the plot's number against something else**, and look at it in a browser: tests do not see layout.

## Open

- **Skill in a situation.** Everything here mixes what a model does on a board with which boards its own play reaches. The lead:
  given the same live and dead rows, what does the next piece do? `P(clear | live rows)`, `E[lines | live, dead]`. Each
  bin should be trusted by its number of *games*, and two arms compared only where their boards overlap. Where they do not,
  that is the answer, not missing data.
- **A reference player.** A random policy, or a simple heuristic, on the same harness, to say what any number means in absolute
  terms.
- **Per-row sealing and unsealing**, tracked across clears. (Reachability for real pieces rather than a 1x1 is declined, not
  open: [prior art](#prior-art).)
- **A strict cost frontier**: the arms that nothing beats on both burden and tokens.
- **Piece search**, held off: it needs care about rule 3.
- **One distinguishability score for the whole fingerprint**: a classifier trained to tell which arm a decision came from,
  cross-validated by game, read as its AUC (0.5: the arms are one player as far as any column can tell). `compare` is per
  column; this would see joint differences. It needs a classifier dependency the project does not have.
