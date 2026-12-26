# Test for five more rounds: level, roll, both or save

**What:** `tftlab.choices` runs the round 4-2 test at 3-2, 3-5, 4-1, 4-5 and 5-1. The rules are in `docs/tests/choice-at-five-rounds.md`. It uses `choice.py` unchanged and refuses to run if that file differs from the 4-2 freeze, or if the spots of any round are not the ones whose fingerprint is on the page.

**Why:** 4-2 was a trial pass. The same question at the other rounds needs the same method, fixed before any score, and all five answers reported together.

**Checked:** tests on made-up games. On real games only counts were made: 903 to 980 spots a round, 48 players. The labels and inputs were read again from the original recordings: the choice agrees in every round read.

**Limits:** no score yet; it runs once, after a second person freezes the page. Same older games as 4-2, so a pass stays a trial. It says what is usual, never what is better.
