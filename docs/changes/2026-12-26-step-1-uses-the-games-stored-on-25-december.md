# Step 1 of the rule tests uses the games stored on 25 December

**What:** `samespot run --step 1` now takes a fixed set: the 1,046 open old challenger games that were stored when the 25 December download list was finished. The ids are in `data/lab/step1-games-2026-12-25.json` (git-ignored, sha256 starts `d64eb404659a74bc`, checked at every run). If one of them is missing or is not an open old game, the run refuses before it uses up its one try.

**Why:** the rules page says step 1 runs once that list has been tried, "on the games stored at that moment". This could be read two ways:

- **A (chosen):** the moment the list was finished, 25 December. 1,046 games.
- **B:** the moment the run starts, as the code did. 1,099 games: 53 older games came in with the download of 26 December.

Sides (A / B of each rule) in the groups that hold both choices, counted without places:

| Rule | Reading A | Reading B |
|---|---|---|
| 1 | 553 / 423 | 580 / 438 |
| 2 | 472 / 87 | 492 / 92 |
| 3 | 298 / 169 | 310 / 175 |
| 4 | 337 / 81 | 350 / 85 |
| 5 | 304 / 50 | 316 / 50 |

The lead chose A before any result was seen and before any rule was run. With A, the day of the run cannot change the games. The rules page is unchanged. Reading B is not run, also not as a comparison. The 53 games are used in neither step: they are not in step 1, and step 2 takes only games from 26 December on.

**Checked:** the 1,046 come from what was stored, not from end dates. A copy of the store saved on 25 December holds exactly the 1,308 ids of the list, and each of the 53 others is in the log of the 26 December download. Two new tests failed first (later games were taken; a wrong set was not refused), then passed. One of them also checks that the ids and the log line are written before places are compared. A fresh worker, who did not write the code, rebuilt the test from the page and compared both on made-up games: no difference in fields, spots, sides, groups, ranges, checks or verdicts for the five rules; the games of step 1 were the one open point.

**Limits:** step 1 can only reject a rule or give no verdict.
