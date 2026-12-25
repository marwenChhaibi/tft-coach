# Lab season simulator: units that must be unlocked can be found

**What:** some units only come to the shop once a player has unlocked them. The simulated player now finds those that are in its plan, or that
it held at the start, as often as any other unit of the same cost. Before, those shop slots stayed empty for everybody.

**Why:** real players hold 1.6 copies of such 4-costs at 5-1 and 1.6 of such 5-costs at 6-1. The simulated player held almost none, so part of
every plan could never be finished. With the usual 5-costs it was already level with real players at 6-1 (2.5 copies against 2.4).

**Checked:** one more test. Older half of the games, 6 plays each, two draws, the same draws before and after:

| Start | Average place, real | Before | After | Board value at 6-1 against real, before | After |
|---|---|---|---|---|---|
| 3-2 | 3.76 | 4.44, 4.56 | 4.37, 4.53 | -7.2, -8.4 | -6.3, -8.1 |
| 4-2 | 3.75 | 4.44, 4.49 | 4.38, 4.42 | -6.3, -7.0 | -4.2, -5.2 |

No judged number is outside its limits in any of the four. A check that does not use our fight model: these units fill 6% of the simulated 5-cost
slots, against 11% measured in real shops, and 5.5% against 6.3% for 4-costs. So they do not come too often.

**Limits:** a small step, still not proven, and still 0.6 to 0.8 of a place too weak. The unit is in the shop from the start of the simulated
game, although the real player may have unlocked it later. There are still too few of these units (5-costs at 6-1: 0.6 copies against 1.6). One
possible reason, not checked: real players also unlock units that are not on their last board. Next: too few level 9s at 6-1 (49% against 74%) and what players do to unlock.
The later half was not used. Games from 26 December on are the clean check.
