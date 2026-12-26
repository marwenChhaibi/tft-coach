# Step 1 of the rule tests: results on old games

**What:** step 1 was run once for each of the five frozen rules, on the same 1,046 old challenger games. One rule is rejected. The other four have no verdict yet.

Gap = average final place of side A minus side B, inside the same spots. Below zero means A finished better. Ranges are 95%.

| Rule | Games A / B | Gap | Range by lobby | Range by player | Earlier health (check 4) | Same boards (check 5) | Outcome |
|---|---|---|---|---|---|---|---|
| 1. Stay level 3 at 2-1 | 553 / 423 | +0.31 | +0.04 to +0.58 | +0.04 to +0.57 | not run, counts as passed | pass (two-stars and gold) | rejected |
| 2. Pay for level 6 at 3-2 | 472 / 87 | -0.49 | -1.04 to +0.08 | -1.14 to +0.16 | pass | pass | no verdict yet |
| 3. Pay for level 7 at 3-5 | 298 / 169 | -0.35 | -0.78 to +0.07 | -0.76 to +0.07 | pass | pass | no verdict yet |
| 4. Pay for level 8 at 4-2 | 337 / 81 | -0.39 | -0.92 to +0.11 | -1.00 to +0.21 | pass | pass | no verdict yet |
| 5. Roll at level 8 at 4-2 | 304 / 50 | +0.15 | -0.46 to +0.74 | -0.38 to +0.73 | fail: -2.85 (-5.67 to -0.02 by lobby) | pass | no verdict yet |

**Why:** old games may reject a rule before new games are spent on it. A rejected rule is not opened in step 2; the code refuses it.

**Checked:** no run crashed. Every run used exactly the saved 1,046 ids and the committed code, and the opening log holds one line per rule. No game from 26 December on was opened: those were only counted.

**Limits:**
- Step 1 can only reject. A gap below zero here confirms nothing.
- Rule 1's ranges only just stay above zero, and in each half of the games alone they include zero. Five rules were tried, with no correction for that. The frozen rule still says rejected.
- Players choose their side themselves. "Rejected" means that players who stayed level 3 finished worse in like spots, not that staying causes it.

**Correction, same day:** the first version of this note had the numbers of checks 4 and 5 swapped. On the rules page, check 4 is the earlier health and check 5 is the same boards. Only the labels were wrong. The program's output and the saved results call the checks by name, without numbers, so they are right and unchanged. No rule was run again, and no verdict changes.
