# Lab season simulator: no ranking of comps from 3-2, and why the plan makes no difference there

**What:** `season check` now prints what may be said about comps. From any start before 4-2: no ranking. From 4-2 on: a trial only. `season.ranking(at)`
gives the same answer to any other tool that wants to use a place from the simulator. How the simulator plays is unchanged: the one fix we tried did
not help and was taken out.

**Why:** from 3-2, a plan from similar games did no better than a random one. We looked for the cause before changing anything.

**Checked:** one more test; the full lab suite (350 tests) is green. The numbers below are from the older half only: 238 spots at 3-2, 6 plays, two draws. Levels and gold are the real
player's for every plan. Place against a random plan (minus is better, 95% range about 0.1, last column about 0.16):

| Plan | As the simulator plays | Its units always fielded | Its units handed over at 4-1 |
|---|---|---|---|
| Real last board | -0.12 | -0.25 | -0.16 |
| From similar games | -0.09 | -0.18 | +0.03 |
| Best tenth by the fight model | -0.14 | -0.43 | -0.87 |
| Worst tenth by the fight model | +0.47 | +0.62 | +1.54 |
| Same costs as the real one, no shared traits, no items | -0.36 | -0.29 | -0.19 |

**What it says:** the plan is used, because a very weak one loses. But a comp without shared traits does as well as the real one. That is wrong, and it has two causes:
- **Too little of the plan arrives.** With the real last board as the plan, 36% of it is on the board at 4-2 and 42% at 5-1. Real players had 63% and 83% of
  their own last board there. At 5-1 the simulated player owns only 47% of it, so it is mostly a matter of finding units, not of fielding them.
- **The quick fight model does not reward it once it is there.** With 80% of the plan on the board from 4-1, real and random plans still end nearly level.
  On the handed-over boards at 4-2, the quick model gives the comp without shared traits the same chance as the real one (85% each); the frozen mix of fight models gives
  74% and 82%. At 5-1 the mix gives simulated boards 36% against the rivals real boards beat 52% of the time; the quick model sees no difference (54% and 52%).

In real games the last comp does go with place: from similar 3-2 spots, the best quarter of comps ends 1.35 places better than the worst (standard error 0.27). That
is an upper limit, because the last comp carries hindsight. But real players who ended closer to the plan from similar games did not clearly finish better (0.08 of a place, standard error 0.10).
So the simulator should tell good comps from bad ones at 3-2, but a near tie between this plan and a random one may be right.

**The fix tried and taken out:** choosing whom to field and buy by what recorded players fielded, instead of by the fight model's points. It guesses real choices better (84.5% against
77.1% of pairs, on games it was not learned from) and big traits became as common as in real games (0.58 a board at 5-1, before 0.15). But no more of the plan reached the board (39%, before 42%),
and in the frozen mix its boards won less often (25% against 33%, 100 spots, difference 4 to 11 points). The rule for keeping it was written before the run, and asked for better on both.

**Limits:** still not proven. The mix has not been checked on boards nobody played, so the size of its differences is not certain. The later half was not used,
nor any game from 26 December.
