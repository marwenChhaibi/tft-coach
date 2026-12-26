# Lab season simulator: loot that arrives as units was tried twice and not kept

**What:** a note only, no code changed. In real games some units come without a purchase (loot). The simulated player gets their price as gold instead.
Tried: from stage 3 on, the loot units of the donor game arrive as units, and their price is taken off that round's extra gold. The total per round
stays the same. Rounds without recorded shops keep their value as gold.

**Why:** on the same spots, loot was the largest part of what `--plan start` misses on the board at 5-1: 5.5 gold there, 0 in the simulator.

**Checked:** older half only, 6 plays a spot, starts 3-2 and 4-2. The rule (six conditions, all needed), the two tries and their draws were written
before the first run, and nothing was changed after it. Both arms left out donors that ended within an hour of the spot's own game.

| | Try 1: a unit the donor's player held becomes one this player holds | Try 2: always the donor's own unit |
|---|---|---|
| Board at 5-1 closer to real, from 3-2 | .48 gold, 95% range .08 to .88: holds | .13, range -.26 to .53: **fails** |
| Board at 4-2 stays right | holds | holds |
| No judged limit newly missed | 7 to 11 missed from 3-2, both draws: **fails** | one draw 7 to 8: **fails** |
| Gold gap not larger on average | .11 larger: **fails** | .14 larger: **fails** |
| Board at 5-7, places | hold | hold |

Limits newly missed in try 1: gold at 3-6 and 3-7, level at 4-6 and 4-7, each just over its limit. In try 2: gold at 3-6. The plan was already short of gold
and level there. From 4-2 nothing changed in either try (5 missed before and after).

Gold lost because a round's extra gold went below 0 was at most .13 a game, against 7 to 12 gold of loot units. It does not explain the result.

Loot units fielded a round later: 55% and 27% (real 63%). Gone by then: 39% and 64% (real 25%).

**Limits:**

- The board part of try 1 is real on these spots, but the rule asked for all six, so it is out. No third try.
- The simulated player still gets loot as gold, so its boards from 5-1 on stay a little too weak.
- `--plan start` still does not pass the check. Not proven; the later half was not used, nor any game from 26 December.
