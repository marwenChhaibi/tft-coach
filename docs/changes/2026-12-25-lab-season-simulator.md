# Lab: play a game forward, round by round (not proven)

**What:** `lab/tftlab/season.py` starts from a real spot and plays the rest of the game: income, interest, streaks, experience, shops, units, items,
fights and health, until you are out or last. You give it a plan (units, levels, how low to roll). Run it as the module `tftlab.season`, with `check`.

**How:** income, experience and shop odds are the game's own rules. Loot, the pace of items and the seven rivals come from recorded challenger games.
Which units a player buys and fields is a guess: the strongest together, by the points of our own fight model. The fight is a part you hand in, so
the combined fight simulator can replace the quick one.

**Why:** a comp has to be judged with its gold, its odds and its rivals, not by its final board.

**Checked:** 23 tests in Docker on made-up games. Then 400 real spots at 3-2 on 19.2b, each played 4 times with that player's own levels, gold kept and
last board. Pass mark, written before this run: average gold, level and health at every round up to 6-1 within a quarter of the real 10% to 90% distance.

**Result: NOT passed.** 50 of 51 numbers are close enough. Gold at 5-7 is not: 12.7 too low, 11.8 allowed.

| | Real | Simulated |
|---|---|---|
| Gold at 4-2, middle player | 20 | 16 |
| Level at 5-1, middle player | 8 | 8 |
| Health at 5-1, middle player | 38 | 40 |
| Gold value of the board at 5-1, middle player | 61 | 54 |
| Gold value of the board at 6-1, middle player | 86 | 73 |
| Average place | 3.85 | 4.79 |

**Limits:**
- Nothing from it is advice. It plays worse than a challenger: late boards are too cheap, and it finishes almost one place lower.
- It does not predict one single game: the link between the real and the simulated place is 0.08.
- The later half of the games was looked at twice. The first version was far off there (gold up to 35 too high). All tuning after that used the older
  half only, about 30 settings, and the pass mark was written after that first look. Games from 26 December on are the clean check.
- The model that picks the units also judges the fights, so it is partly marking its own work until another fight simulator is plugged in.
- No augments and no positions.
