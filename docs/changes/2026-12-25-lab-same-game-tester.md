# Lab: the same-game rule tester

**What:** `lab/tftlab/rules.py` compares players of the same lobby in the same spot who made different choices, and says `ok`, `learning` or
`off`. `madeup.py` makes games whose answer is known, to measure how often the tester is wrong.
- Next to the verdict it always prints a warning: better players may simply choose A more often, so "ok" means "players who do this finish
  better", not "doing this makes you finish better". The verdict rules did not change for it.
- Guards added after the check: each choice must be worth at least 20 equal players; the earlier health must be known in 90% of the compared
  games; differences that are only rounding count as zero; malformed rules and impossible health values are refused.

**Why:** one habit is only worth advice if it survives luck, repeated players and unequal starting health. One person built it, another checked
it, a third tried to break it. The third found that choice A made by only six people was `ok` too often without any effect. That was
real, not simulation noise. The limit stayed at 5%; the method changed.

**Checked:** in Docker, on made-up games only. No rule was run on real games.
- 179 lab tests pass. 68 deliberate faults put into the tester: the fast tests catch all 68.
- No effect, choice A made mostly by 6, 15, 25 or 40 regulars, 100 games, 2,000 runs per setting, number and seeds fixed beforehand: false
  `ok` in 0.0% to 2.9% of runs, 3.7% at the upper end. Without the new guard: up to 5.5%.
- No effect, 200 players, other seeds, by the checker: 2.65% at 100 games (3.45% at the upper end), 1.75% at 1,000.
- A real difference of one place was found in 92% of runs at 100 games and 94% at 1,000, measured before the new guards.

**Limits:**
- Hidden skill passes as `ok`, and more games do not help. This is why the warning is always printed.
- The regulars setting at 1,000 games was still being measured at this commit.
- An effect that ended halfway is still `ok` in about 20% of runs, so use one patch period.
- The same match under two ids counts twice; remove doubles first.
- The earlier-health check stops about 5% to 7% of sound rules.
