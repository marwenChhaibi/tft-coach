# Lab: the across-games result says what "confirmed" means

**What:** every opened result of `samespot` now prints, right under the verdict, that players choose their side themselves and better
players may pick one side more often, so "confirmed" means "players who do A finish better", not "doing A makes you finish better".

**Why:** the test compares real players. It checks boards and earlier health, but not skill that leaves no trace there.

**Checked:** in Docker, on made-up games: the 62 tests of the file pass, and those for this line failed before the change. They check it on
all five rules in both steps, and that it is absent when nothing was opened.

**Limits:** words only. No number, verdict, limit or rule changed, and `TFT rules to test.md` was not touched.
