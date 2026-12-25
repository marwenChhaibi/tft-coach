# Lab season simulator: the player goes with the units it finds

**What:** when the simulated player holds a pair that is not in its plan, that unit takes the place of a planned unit of the same cost with
fewer copies, with its items. A plan can list units under `fixed`: those are never replaced. Without `fixed`, the whole plan stays fixed, as
before, so a test of a named comp still tests that comp.

**Why:** at 5-1 the simulated player held as many 4-cost copies as real players (7.4 against 7.1), but spread over the wrong units: 4.2 in planned
units against 6.8, and 1.34 units with two stars against 1.76. It waited for units that never came. Real players take what comes.

**Checked:** two more tests. Then the older half of the games, 6 plays each, with draws not used while choosing:

| Start | Average place, real | Before | After | Board value at 5-1 against real, before | After | At 6-1, before | After |
|---|---|---|---|---|---|---|---|
| 3-2 | 3.76 | 4.67 | 4.53 | -8.2 | -5.7 | -10.4 | -7.7 |
| 4-2 | 3.75 | 4.56 | 4.52 | -4.8 | -3.5 | -9.2 | -7.3 |

A small step; from 4-2 the place hardly moves. One number got slightly worse: from 3-2, gold at 5-7 is now 12.6 below real games, just outside
the 12.2 allowed.

**Tried and left out (older half, 3 plays each):** buying only what helps at once, only planned units, a full shop pool, no locked shop slots,
switching for 4-costs and up only, switching on a single copy. None was clearly better.

**Limits:** still not proven, and still about three quarters of a place too weak. Too few 5-costs (at 5-1: 0.9 copies against 1.6) comes next.
The later half was not used. Games from 26 December on are the clean check.
