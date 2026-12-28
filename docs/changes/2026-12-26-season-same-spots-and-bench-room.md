# Lab season simulator: gold is compared on the same spots, and no buying without bench room

**What:** two changes in `lab/tftlab/season.py`.

1. `check` compares, at every round, only the spots still in on both sides, each counted once. **The judged comparison changed.** Its limits did not get wider: the formula is the same (a
   quarter of the distance between the real 10% and 90%) and the limit can never be above what all real games together give (12.2 gold at 5-7). The old number is still printed, not judged.
2. The simulated player no longer buys a unit outside the plan that it would sell at once for want of bench room.

**Why:**

- At 5-7, 254 of 666 simulated plays (38%) had outlived their recorded game. Nothing was left to compare them with, and they rolled down to 10 gold, a number without a source. The old gap at
  5-7 was 12.2 gold from 3-2 and 9.4 from 4-2; on the same spots it is 5.0 and 3.8. Matching on health and level at 5-1 alone does not close it.
- The simulated player bought units for twice as much gold as real players and sold them again in the same round.

Real games still in, of 238: 5-1 218, 5-2 207, 5-3 187, 5-5 166, 5-6 145, 5-7 143, 6-1 117, 6-2 78, 6-3 39.

What is left of the gap at 5-7, from 5-2 on: 8.6 gold more on rolls and 3.0 less from interest, streaks and wins, against 4.2 less on experience and 5.6 less into units.

**Checked:** older half only, 6 plays a spot, starts 3-2 and 4-2, two unused draws for each test, every rule written before its run.

| Tried | Result | In the code |
|---|---|---|
| Rolls at most what the recorded player rolled | gold at 5-7 from 4 too low to 21 to 38 too high | no, a diagnosis only: it knows the future |
| Rolls and gold of a real player in a like spot (other games) | gold at 5-7 from 10 to 14 too low to 18 to 26 too high, places .25 to .30 worse | no |
| No buying without bench room, second and last try | buying by 5-1 from 201 to 205 down to at most 125 gold; no limit missed; plan owned at 5-1 57.4%, before 56.0 and 56.6% | yes |

So the extra rolls are a sign, not the cause: without them the gold piles up. Too little goes into units and experience.
The finished code gives exactly the numbers of the tested version. All 356 lab tests pass, three of them new, with made-up games.

**Limits:**

- **The check is easier to pass at 5-7 than before.** On the old comparison the bench change would sit at the limit again (11.2 to 12.2 from 3-2, limit 12.2). In its first try, judged that
  way, it failed. That is why each change also had to be no worse than the simulator without it.
- **Two of the three plans know part of the future.** "Last board" takes units, items, levels and gold from the recorded game itself; "similar games" takes levels and gold from it. Their
  match on gold and level is partly built in. Only `--plan start` knows nothing after the starting round.
- **`--plan start` does not pass the check:** from 3-2 gold is 9 too low at 3-5 and 3-6, from 4-2 it is 13 to 14 too low at 5-7, and level is up to .9 too low from 5-2 on. That is the plan a
  fresh spot would need.
- The final `check` from 3-2 and 4-2: gold, level and health close enough at every round. Gold at 5-7 is 4.5 and 3.8 too low on the same spots, 12.2 and 9.5 between everybody.
- Plays that outlive their recorded game still use the 10 gold and still count in the places. They are out of the judged gaps only.
- Not proven. The later half was not used, nor any game from 26 December.
