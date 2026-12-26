# Lab season simulator: a planned unit already held keeps its place, and `comp --sim` says what it may claim

**What:**
- When the simulated player finds a pair outside its plan, that pair now only takes the place of a planned unit of the same cost it holds none of. Before, it could
  also push out one already held, if that one had fewer copies.
- `comp ask` and `comp grade` with a simulator's forecast print the line from `season.ranking`: no ranking of comps from 3-2, a trial only from 4-2.

**Why:** from 3-2 the simulated player owned about half of its plan at 5-1. For every planned unit we looked at what happened. Plan from similar games, weighted by unit cost,
older half only; real players (210 recorded games) did not know that plan:

| At 5-1 | Simulated, before | Real |
|---|---|---|
| Owned | 48% | 52% |
| Never seen in a shop | 20% | 17% |
| Seen, not bought | 6% | 16% |
| Had it, then sold it | 26% | 14% |

So the shops are not the cause, and neither is gold (under 1%). Of the 26% sold, 20 were units pushed out of the plan by a pair, 3 were sold because the bench was over
its limit and 3 had all their stars but were not played.
Of their own last board real players owned 87% at 5-1, but that is hindsight: an upper mark, not a target.

**Checked:** the rule for keeping the change was written before the run: 238 spots at 3-2 and 237 at 4-2, 6 plays, two unused draws, two plans (the check's own, and from similar games). It holds:

| | From 3-2, before | After | From 4-2, before | After |
|---|---|---|---|---|
| Plan from similar games owned at 5-1 | 49%, 48% | 57%, 55% | 67%, 67% | 72%, 72% |
| The same, on the board | 43%, 43% | 51%, 50% | 63%, 63% | 67%, 67% |

Gold, level and health miss no judged limit, before or after, and their distance from real games moves by at most 0.22 gold, 0.01 level and 0.1 health.
The two tests of the old swap rule now describe the new one, with two more cases; one more test for `comp`. The line was also seen on real games from both rounds.

**Limits:**
- This does not make the simulator play better. The board at 5-1 is worth 0.4 to 0.9 gold less against real ones, and the place is 0.02 to 0.08 worse in seven of eight comparisons and 0.04 better in one, all within the noise.
- The plan is now owned a little more often than by real players who did not know it (55 to 57% against 52%).
- The simulated player still spends twice as much on units by 5-1 as real ones (201 gold against 99) and sells far too often. That is not explained yet.
- The stop on ranking comps from 3-2 stays. Still not proven. The later half was not used, nor any game from 26 December.
