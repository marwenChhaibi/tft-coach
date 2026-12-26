# Lab season simulator: gold kept late comes from real games, and a levelling rule that was not kept

**What:** in `lab/tftlab/season.py`, the 10 gold a plan kept where its recorded games stop had no source. It is replaced by `kept`: the middle gold of the real players still in at that
round, from the older games that also give the rivals. A round with fewer than 20 of them takes the round before it. That is 22 gold at 5-1, 10 to 13 from 5-2 to 5-6, 27 at 5-7, 12 at
6-1 and 3 to 4 later. Levelling was studied and one new rule tried; it is not in the code.

**Why:** `--plan start` is the only plan that knows nothing after the starting round, and it is too low on gold and level. Where the gold parts from real games, up to 5-7, on the same spots:

| Simulated minus real | from 3-2 | from 4-2 |
|---|---|---|
| Gold on experience | -42 | -33 |
| Gold on rolls | +40 | +35 |
| Gold on units | -6 | -3 |

Experience money goes into rolls. Real players also level at 5-1 and 5-2 with 63 to 67 gold in hand; the simulated player has 49 to 60.

**Checked:** older half only, 6 plays a spot, starts 3-2 and 4-2, two unused draws for each test, every rule written before its run.

| Tried | `--plan start` | Last-board plan (hindsight) | In the code |
|---|---|---|---|
| Buy as much experience as a real player in a like spot (level, experience, gold, health; other games only) | level gap at the failing rounds only from .68-.71 to .66-.70, levels newly missed at 4-6 and 4-7 from 3-2, board further from real, places .08 to .27 worse | not run | no |
| Gold kept late from real games | no real change: same limits missed, places within .004 | gold between everybody still in at 5-7 from 9.3-12.0 too low to 4.4-6.0 too low, no limit missed, places the same within noise | yes |

The levelling rule was allowed two tries and used one. Asked about real players themselves it gives nearly what they bought (10.2 gold at 5-1, real 11.8). The simulated player asks it with
less gold in hand (42 at 5-1, real 49), and players that poor do not level. So the gold in hand has to be right first.

All 357 lab tests pass, one of them new, with made-up games.

**Limits:**

- **`--plan start` still does not pass the check:** 7 numbers missed from 3-2 and 5 from 4-2, the same before and after. From 3-2 gold at 3-5 and level from 5-2 on; from 4-2 gold at
  5-7 and level from 5-5 on.
- The other plans take levels and gold from the recorded game itself, so for them this only shows that nothing broke.
- Not proven. The later half was not used, nor any game from 26 December.
