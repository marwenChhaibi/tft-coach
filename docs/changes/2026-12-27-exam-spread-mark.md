# Exam: the "8 in 10 inside the spread" mark could not be passed on health

**What:** in the question about the next round, the mark on the low and high values changed, for gold and for health.
- Before: 75 to 85 in 100 real values had to fall inside.
- Now: at most 25 in 100 strictly outside, and at least 15 outside or exactly on an end. On each side: at most 15 strictly outside, at least 5 outside or on the end.
- The made-up results in `trial.py` now use the real changes of that round, so health stands still as often as in real games.

**Why:** in 23 to 53 of 100 spots no health is lost. The right high value is then exactly the health the player has, and it counted as inside.
A perfect bot had 92 in 100 inside and always failed. One whose spread was 20% too narrow could pass.
The first made-up results were smooth, without equal values, so our own trial did not show it.

**Checked:** tests written first. A right spread passes with and without equal values. Too narrow, too wide and one-sided spreads fail.
On made-up next rounds a bot that knows the truth passes the whole question 10 times in 10.

**Limits:** when many values are equal, a spread 20% too wide still passes about 4 times in 10. The error marks have to catch that.
The trial with shuffled answers runs again for this question, because its first run uses the old mark. The exam is not frozen.
