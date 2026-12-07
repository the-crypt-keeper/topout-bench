# Reading it

What each view shows, what to look for, and what it does not say. The pictures are snapshots of the public dataset, and the examples name arms in it: look at the data for what it says now. Every figure is in the
Explorer and in `topout-plot`.

- [Words](#words) · [A tour](#a-ten-minute-tour) · [Burden against thinking](#burden-against-thinking) ·
  [Every game](#every-game) · [Decisions](#decisions) · [The triangle](#the-triangle) · [Moves](#moves) ·
  [One game, one piece](#one-game-one-piece) · [Comparing](#comparing-arms) · [Not measured](#what-none-of-it-says)

## Words

| word | meaning |
|---|---|
| **arm** | games played the same way: one model, one sampler, one effort |
| **ladder** | a model's arms in effort order. One model can have two (Inkling with and without a token budget) |
| **piece** | one tetromino, one conversation. A game is up to 100 |
| **planning reply** | a piece's first reply, or the first after a restart (in older runs, also a retry of it). This is where the thinking is |
| **execution reply** | every later reply for that piece: mostly pressing buttons |
| **sealed cell** | an empty cell nothing can reach until what covers it clears. Drawn orange on boards |
| **dead row** | a row holding a sealed cell. It cannot complete until dug out |
| **live row** | any other row of the stack: still completable |
| **burden** | dead rows averaged over all 100 turns of a game. A turn after the game ended counts as 20. 0 is perfect, 20 is worst |
| **truncated** | a reply cut off because the model ran out of room. In runs before 2026-11-28, cut off by a token cap and tried again, every attempt counting |
| **nudged** | a reply with no tool call; `wait` was pressed for it |
| **lost** | a decision the model ran out of room for (in older runs, one whose every capped attempt was truncated): `wait` was pressed and the piece's conversation started over |
| **score** | the game's own, at its end. A four-line clear pays far more per line than a single |
| **seconds per piece** | game time per piece. Thinking costs none: it is spent by presses and by gravity, and `wait` costs the most |
| **reached the end** | all 100 pieces placed. Otherwise the game **topped out** |

## A ten minute tour

    uv run topout-explore.py --dataset results

1. **All arms.** The plot opens on each model's best arm. Switch to **best for its tokens** and watch which dots move:
   those are the models where playing best and playing cheaply are different choices. Type "Claude Haiku 5.5" in the
   filter and choose **every arm** to see its ladder climb up and right.
2. Click **Claude Haiku 5.5 medium**. Press **Play**. The games start alike and fan out: some stay low, some fill up
   with orange. Watch the triangle climb with them.
3. In **compare with**, add Claude Haiku 5.5 max. Same scrubber, same colours. Compare where each one lives.
4. Go back, click one of medium's worse games, and find the piece where the orange bars step up. Click it.
5. Read what the model was thinking, and look at the board it was shown before each button.

## Burden against thinking

![burden](../www/img/burden.png)

One dot per arm. **Up is better** (the axis runs from 0 at the top), **left is cheaper**. Tokens are the mean per piece, for
the piece's whole conversation, long tail included: what it costs. Whiskers are the 95% interval of the mean over the arm's games.

- **best per model** (the default) shows each model's best arm on the chosen axis.
- **best for its tokens** shows each model's arm nearest the top left corner: the best value, at the fewest tokens of any arm. Both
  axes are scaled 0 to 1 over every arm loaded, tokens in log, and weigh alike (for score, the top is the highest loaded). It is a compromise, not the set of arms nothing beats, and it can pick an arm that plays badly and very
  cheaply.
- **every arm** joins each ladder's arms in effort order. A line that doubles back means an effort setting
  that costs less *and* plays worse than the one below it. It draws at most five ladders (or arms with no ladder), one colour
  each; past five it refuses and asks for a narrower filter, because one colour for all turns lines into a tangle.
- **Colour** in the one-per-model views tells series apart when five or fewer are drawn; past five, every dot is one
  blue and the labels carry identity.

**burden, score, seconds per piece** chooses what up means. Burden is damage; score rewards big clears and spreads the
top apart; seconds is game time per piece, how an arm steers rather than how well it plays ([why](why.md#score-and-seconds)).
The three views follow the choice.

The filter chooses which arms are drawn; nothing chosen is every arm. It never moves the axes or the corner.

**Look for** slope: how much better play each doubling of tokens buys. **Remember** that burden changes character down the
axis. At the top it is damage on boards that were played; at the bottom, where games top out early, most of it is turns the games
never played.

## Every game

![games](../www/img/games.png)

A table, one row per arm the plot above draws (one per model, or every arm), best first on the measure chosen above (burden, score or seconds per piece). Each row's strip has
one mark per game on that measure, better to the right: **squares** reached the end, **circles** topped out, the bar is the
arm's mean. Every row shares one scale, set by every game loaded, so the filter never moves it. This is the comparison itself;
the interval above is a summary of it. Click a name for the arm, a mark for the game.

The columns beside it are the arm's mean burden, score and seconds per piece, the pieces it played over all its games, and how
many of those cleared 1, 2, 3 or 4 lines at once.

**Look for** shape, not only position. A wide spread (Haiku medium) is one policy that sometimes holds together and
sometimes does not. A tight group with a few stray games (MiMo) has a mean that describes few of its games. Reaching the end is
not the same as playing well: a game that tops out late can carry less burden than one that survives.

## Decisions

![decisions](../www/img/decisions.png)

On each arm's page, and for the arms compared. A fingerprint per arm. **Blue, up, is planning. Orange, down, is execution.** They are different populations and are never
added together; each is a share of its own phase.

| column | reading |
|---|---|
| completion tokens | log scale, 16 to 65k. Each half is scaled to its own tallest bar, so compare *shapes and positions*, not heights. Black is truncated |
| calls / reply | tool calls per reply, 0 to 6+. 0 is a nudge. Each half is on one scale for all the arms drawn |
| buttons | two strips: planning over execution. Green start, amber left, pink right, dark green rotate, purple drop, red wait |
| replies / piece | both phases together: it is a property of the piece |
| truncated, nudged | shares of that phase's replies, planning over execution |
| lost | share of that phase's decisions (accepted replies and lost ones) the model ran out of room for (older runs: every attempt truncated) |

What to look for, with examples above:

- **Where effort goes.** Along a ladder the blue hump slides right. Whether the orange one follows says if the model
  re-plans while steering (DeepSeek, Inkling, MiMo: long orange tails) or mostly executes (Haiku below max, Flash Next).
- **Two ways to start.** Hy4, Inkling and Haiku max answer the paused board with a lone `start` (a planning strip that is
  nearly all green) and steer afterwards. Gemma sends the whole plan in one reply, then mostly `drop`s.
- **One button at a time or bundled.** A single tall bar at 1 call, or a spread to 6+.
- **Waiting.** A wide `wait` segment in the execution strip: Inkling has one at every effort.
- **The cap, in runs before 2026-11-28.** A black bar at the right is the sampler's token limit shaping the arm, and where an arm presses against it its planning was censored ([why](why.md#what-failed-and-how-we-could-tell)); MiMo plans against it constantly. Compare Inkling max with 40k max: the tail moves in from the cap and the rest of the fingerprint stays.

## The triangle

![triangle](../www/img/triangle.png)

Every board a piece spawned into is a point: live rows across, dead rows up. The rest of the 20 rows are empty, so the
dashed line is a full board. Colour is the share of the arm's pieces, in log, on one range for all panels. Rings are each
game's last board (squares reached the end, circles topped out).

**A dense bottom left corner is a good player.** How the rest smears is the style:

- **Up** (a stripe at 2 to 4 live rows): play buries holes and they accumulate. A top-out's last board always sits on
  the dashed line, because the piece that could not be placed counts as part of it ([why](why.md#the-triangle-and-moves)).
- **Along the floor**: lots of completable rows and no damage, as when saving for a four line clear, or building towers.
- **Both**: less consistent play.

There is **no time** in the picture, on purpose. Its unit is the piece, so an arm with longer games simply has more of
them. The Explorer's scrubber adds time as motion: the cells fill in as you move it, and rings show the games still going.

Consecutive boards in a game differ by one piece, so the cells are not independent samples. Read the shape; do not put much
on a faint cell.

## Moves

![moves](../www/img/moves.png)

Every placement: lines cleared across, sealed cells added up (below zero is dug out). Colour is its share of the arm's
placements, log, one range for all panels. The numbers are each column's mean change in sealed cells, and its count.

- **The 0 column's upper tail** is the damage. Is it erosion (many +1s) or catastrophe (a few +15s)?
- **Below zero** is digging out, which only a clear can do.
- **Columns 2, 3 and 4** show a player saving its clears. Compare Haiku high with max: fewer clears, more of them fours.

## One game, one piece

![one piece](../www/img/explore-piece.png)

A **game** page plots its tokens per piece (planning and execution), where it was truncated, nudged or lost a decision, dead and live rows
on each board, and every board. This is the one place piece number is an axis: it is one game's history, not a comparison.

A **piece** page shows the board before and after, and each reply: its phase, tokens, calls, the board shown before each
press, and the model's thinking. Haiku's thinking is followed in its journals by an encoded block that the app leaves out.

## Comparing arms

![compare](../www/img/explore-compare.png)

Up to four arms side by side share one scrubber, one triangle range, one moves scale and one set of fingerprint scales.

- Intervals that do not overlap rule out equal means. **Intervals that overlap say nothing.** Look at the two sets of games.
- An arm has as many samples of burden as it has games, whatever the number of pieces.
- Games are not paired: the deal depends on the play.
- Effort names are not comparable between models. Tokens are.

## What none of it says

- **Nothing here isolates skill from situation.** A strong player's boards are easy because it kept them easy. Comparing what
  two arms do *from the same board* is the open problem ([why](why.md#open)).
- **An arm is a served model.** Quantisation, engine, chat template, parser and token cap are all in it. A `think` arm on
  one engine is not the model's final word.
- **One prompt, and whatever seed and lag a run used.** The run records say which.
- **The last piece has no outcome** beyond the lines it cleared: the journal holds boards before presses, so there is no
  board after it.
- **"Sealed" is generous to the player.** It assumes a 1x1 piece could squeeze anywhere, so a pocket no tetromino fits still
  counts as open.
