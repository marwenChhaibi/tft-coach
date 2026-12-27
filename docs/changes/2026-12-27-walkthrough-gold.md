# The walkthrough shows the right gold at the start of a round

**What:** `lab/tftlab/walk.py` now shows the repaired gold, and the health the round began with. It also keeps the numbers the frozen parts went by, in "read by the parts",
and says whether both lie in the same ten of gold.

**Why:** the frozen reader counts a won fight twice, so its gold is 1 too high (sometimes 2) after most won fights. It also leaves out streak gold after monster rounds, so there it is
1 to 3 too low. The field check of `docs/tests/value-of-a-spot.md` found both. The frozen parts stay as they are: the challenger table and the plan still go by the old count.

**Checked:** two new tests on made-up games: a win counts once, a streak pays after monsters, and both numbers stay visible. One older test now compares the plan's gold with the number the plan
started from. On the real walkthrough only the start numbers changed.

**Limits:** the gold at the start is still worked out from the round before. Loot, sales and gold from augments are not in it.
