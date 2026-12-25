# Lab season simulator: loot no longer stops when its game is over

**What:** the simulated player takes loot and items from one recorded game. When that game was over, the loot stopped. Now it goes on with another
recorded game that is still running, never the player's own.

**Why:** late boards were too weak, and part of it was this missing loot.

**Checked:** one more test. Then the older half of the games, 6 plays each, old code against changed code with the same luck:

| Start | Average place, real | Before | After | Board value at 6-1 against real, before | After |
|---|---|---|---|---|---|
| 3-2 | 3.76 | 4.74 | 4.70 | -11.6 | -9.6 |
| 4-2 | 3.75 | 4.69 | 4.64 | -9.6 | -8.0 |

A small step. The simulated player is still too weak, almost one place.

**Tried and left out (older half, 1 or 2 plays each):** buying experience in small steps (levels closer, boards not better), selling spare copies earlier
(boards much worse), holding pairs until the rolling is done (not better). What is still missing: second stars on 4-costs, third stars, 5-costs.

**Limits:** still not proven. The later half was not used. Games from 26 December on are the clean check.
