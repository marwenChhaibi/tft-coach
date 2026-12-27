# How good is this spot: the test and its code

**What:** `lab/tftlab/value.py` with its page `docs/tests/value-of-a-spot.md`. From the spot at the start of a round it gives the chance of each final place,
and compares that with health, level and health rank alone. Also a draft page, `docs/tests/what-changes-the-choice.md`: which fact changes what challengers choose. That one has no code yet.

**Why:** the bot must say how good a spot is, and say "I don't know" where it can't, before it may give reasons.

**Checked:** 23 tests on made-up games: one set passes, one fails. A second reader compared every fact with 924 original recordings.
Two were wrong and were repaired: gold counted a won fight twice and left out the streak gold after monsters,
and health was sometimes from another moment. After the repairs there was no difference left.

**Limits:** nothing was fitted on real games and nothing was judged. The page still has to be frozen by someone else, and the single run needs a written OK.
The earlier choice tests read gold through the same line, so theirs is 1 too high after most won fights and 1 to 3 too low after monsters. Their files are frozen and stay as they are.
