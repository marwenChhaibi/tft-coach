# Lab season simulator: a plan without hindsight, and third-star games shown apart

**What:**
- `season check` now also shows two groups: games whose real player ended with a third star, and the others. The limits are the same, and only the
  overall result is judged. The real last board decides the group, so neither group can be used to claim a pass.
- An added option, `--plan start`. The plan no longer comes from the real player's last board, levels and gold. It comes from what was held at the start
  (board, bench, finished items): the ten most similar games of the older half, what they ended on, and their middle level and gold at every round.
  Games that ended within an hour of the starting game are left out, so its whole lobby is.
- `check` now runs on the older half only, from a list of games made once (`season list`). Games downloaded later cannot move the line.
- **The normal plan of the check stays the old one.** The new one missed the limits (below). It is an option, because a comp has to be judged
  without knowing the last board.

**Why:** the simulated player knew the real last board. We did not know how much of the closeness came from that.

**Checked:** 7 more tests, on made-up games; the full lab suite (349 tests) is green. Then 238 spots at 3-2 and 237 at 4-2, older half, 6 plays each, two new draws, the same games and
draws for every plan. The keep rule was written before the first simulated game. Real average place: 3.76 and 3.75.

| Plan | Names of the real last board | Place from 3-2 | Place from 4-2 | Judged limits |
|---|---|---|---|---|
| Real last board, levels and gold (hindsight) | all | 4.41, 4.43 | 4.44, 4.25 | none missed |
| Units from similar games, real levels and gold | 52%, 77% | 4.36, 4.51 | 4.36, 4.33 | none missed |
| All from similar games (`--plan start`) | 52%, 77% | 4.29, 4.40 | 4.28, 4.11 | missed: level from stage 5, some gold |
| All from ten random games | 23% | 4.35, 4.34 | 4.60, 4.54 | missed: the same kind |

Average gap to real games, hindsight plan and `--plan start` (mean of both draws):

| | Gold | Level | Health | Board value | Third stars (real 0.79 at 5-1, 1.21 at 6-1) |
|---|---|---|---|---|---|
| From 3-2, at 5-1 | -3.4, -3.8 | -0.1, -0.3 | +0.3, +2.7 | -4.7, -3.5 | 0.28, 0.37 |
| From 3-2, at 6-1 | -3.8, -6.7 | -0.4, -0.8 | +3.2, +4.6 | -6.9, -8.4 | 0.28, 0.42 |
| From 4-2, at 5-1 | -2.6, -2.1 | -0.1, -0.2 | -3.6, -2.0 | -2.3, -0.8 | 0.48, 0.44 |
| From 4-2, at 6-1 | -3.5, -6.8 | -0.3, -0.8 | -2.3, -1.0 | -4.9, -6.6 | 0.56, 0.55 |

**What it says:**
- Knowing the last board was worth almost nothing: place changes by +0.01 and 0.00 without it, board value by about 1 gold or less.
- Knowing the real levels and gold is what kept gold and level close. Without them, the simulated player is 0.8 of a level behind at 6-1.
- From 4-2 a matched plan beats a random one by 0.38 of a place (0.29 to 0.48). **From 3-2 it does not** (0.00, from -0.12 to +0.10), and
  neither does the real last board. So from 3-2 the simulator cannot tell a good plan from a random one yet, and must not be used to rank comps there.
- Games with a third star on the real last board stay the big gap, hindsight plan: from 3-2, 73 games, place 5.32 against 3.37 real. The other
  165: 4.02 against 3.94.

**Limits:** still not proven, still 0.4 to 0.7 of a place too weak. The way of matching was chosen on the first quarter of the games, by how much of the last
board it names, among 36 settings. The later half was not used, nor any game from 26 December.
