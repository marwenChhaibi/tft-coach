# A stage without a health table of its own pays the right fixed part

**What.** Added `lab/tftlab/repairs.py`: repairs of the full game, each behind a switch that is off by default. First one, `late`.

**Why.** In games where fights decide the health lost, a defeat costs what recorded players lost in similar defeats of that stage. A group of
recorded games with fewer than 60 usable stage 6 defeats has no table for it and paid stage 5 losses: about 2 health too little each time.
With `late` it still draws from stage 5, and pays the difference of the fixed part on top (10 in stage 5, 12 in stage 6).

**Not the reason:** the 9 and 11 in the fight engine's own table. The full game never reads that table.

**Checked.** Tests first, red without the repair. Marks written before the one run, 3,444 games of copy bot version 5:
off, every game equals the stored ones to the last digit; on, the two groups with a full table do not change; in the third, a stage 6
defeat costs 16.1 on average (14.0 before, real players 16.1), never under 13. The average place moves by 0.006.

**Limits.** Nothing counted for stage 7 and later, which costs what stage 6 does. No augments, no positions; encounters only as Cheaper
Levels in the recorded games. Simulator, not proven. No bot changed.

**Also in the file:** a second switch, `gloves`, for the items Thief's Gloves copy. It missed two of its four marks and moved the average place by
0.03, so it stays off and nothing uses it. Late health passed its marks, but stays off too until a second person has checked it.
