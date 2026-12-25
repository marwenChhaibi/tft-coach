# Lab season simulator: a finished unit that is not played is sold

**What:** a unit of the plan that has all its stars but does not make the board is now sold, and the player stops looking for it. Main units of
the plan stay. Before, such units waited on the bench until the end of the game.

**Why:** at 5-1 the simulated player owns as much in units as real ones (73.9 gold against 72.8) but plays a cheaper board (58.4 against 63.9).
It keeps 7.7 gold in units it does not play, real players 2.7. Most of the difference is three copies or more of one unit (2.75 against 0.15).

**Checked:** one more test. Older half of the games, 6 plays each, two draws not used for choosing, the same draws before and after:

| Start | Average place, real | Before | After | Board value at 6-1 against real, before | After |
|---|---|---|---|---|---|
| 3-2 | 3.76 | 4.46, 4.52 | 4.40, 4.51 | -7.2, -7.3 | -6.7, -6.9 |
| 4-2 | 3.75 | 4.42, 4.34 | 4.39, 4.35 | -5.3, -5.0 | -4.7, -4.2 |

The board is better in all four, the place in three of four; the changes in place are within the noise. One judged number is outside its limit in
one of the four, before and after: gold at 5-7 from 3-2, second draw (-12.9 before, -12.6 after, 12.2 allowed).

**Tried and left out:** counting only units that are not played against the bench limit. The place got better (by 0.09 to 0.12 on the two draws
used for choosing), but the board at 5-5 and 6-1 got further from real in all four, and gold at 5-7 left its limit in one more.

**Limits:** a small step, still 0.6 to 0.8 of a place too weak. The biggest part of the gap is still open: third stars (at 5-1 real boards have
0.8 of them on 1- to 3-costs, simulated ones 0.3). The later half was not used. Games from 26 December on are the clean check.
