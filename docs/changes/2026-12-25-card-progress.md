# The card's progress, and one count for "level on time"

**What:** `GET /api/card/progress` says how often the habit "level on time" was followed, in blocks of 20 games. The plan,
the last game and the progress blocks now use the same function (`backend/app/habit.py`).

- A chance: level 6 by 3-2, 7 by 3-7, 8 by 4-2, when you were one level below in the round before and 10 gold would stay
  after paying. Chances are counted, not games. How gold, price and rerolls are read is written at the top of `habit.py`.
- `last-game`: `habit` is now `{id, counted, why_not, chances}` with one line per level (`taken`, `missed` or `no_chance`),
  instead of `{id, result}`. The id is `level-on-time` (was `levels-on-time`), in `plan` too. The web app reads neither.
- `progress`: `{habit, blocks, left_out, target}`. Blocks start at the first game of the set, so a full block does not
  change when new games come in. The last one may be short: it is shown, with its number of games.
- Only ranked games count. Reroll games, other queues and games without gold and XP per round are listed in `left_out`,
  never as missed. A game with no chance in it still counts as a game.
- `target` is the goal the improvement plan sets, not a result.

**Why:** the old habit looked at whole games, stopped at level 7 and did not ask for 10 gold to stay. It could not be
compared with the improvement plan. This is a habit rate: it is not a skill score or a rank, and `model.name` says so.

**Range:** 95% Wilson range. Chances of one game go together, so their number is divided by the design effect measured
between the games of the block (never below 1). One game counts as one chance. When every chance was taken, or none, there
is no spread to measure and the plain range is used.

**Checked:** the function was compared chance by chance with the count behind the improvement plan, over the same stored
games: no difference. Tests cover the 10-gold edge, rerolls, missing records, other queues, short blocks and the edges of
the range.

**Limits:**
- A reroll is judged in the round before each level, as in the improvement plan's count. A game that turned into a reroll
  later keeps its earlier chance, and is left out only when no chance remains.
- `no_chance` does not say why: already at the level, too little gold, reroll or a round not recorded look the same.
- Buying level 7 at 3-5 is not a chance taken: only the round before the deadline is looked at.
- Like the plan, the answer is `off` when today's patch is not known.
