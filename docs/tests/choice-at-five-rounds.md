# Test page: level, roll, both or save at rounds 3-2, 3-5, 4-1, 4-5 and 5-1

Written before any score was computed for these rounds. Code: `lab/tftlab/choices.py`, which only points `lab/tftlab/choice.py` at another round.
It becomes final when a second person freezes it by commit. After that, the page, the code and the list of games cannot change,
and all five rounds run once.

**Question, for each round alone:** does the small model say what a challenger will do better than a simple table by level and gold?
It is about what players usually do. It cannot say which choice is better, and no final place is read.

## Same as the 4-2 test

Everything not named on this page is as written in `docs/tests/choice-at-4-2.md`, with this round in place of 4-2 and the round before in place of 4-1:
the four choices, the inputs, the table, the model, the settings to pick from, the seed, the player groups, the five parts of the pass mark,
the small model, and what is shown but not judged. **Nothing was changed after seeing the 4-2 result.**
`choice.py` is the same file, byte for byte: the freeze and the run refuse if it, or any file it counts with, differs from the 4-2 freeze.

## Games

- The same list of 993 open challenger games of patch period 19.2b that ended before 26 December 2026, 00:00 UTC. Its sha256 is
  `fac7fdeee11688caa782a1b2d3c8a5b852576df42dd446a7ab962181fb5172ab`.
- These games were used before, also for the 4-2 test. So a pass is a **trial pass** until it holds on newer games.
- The five rounds come from the same games and the same players. **They are not five independent proofs.**

**Fingerprint of the spots.** The ids alone would not show that a recording was read differently. So each round's used spots (inputs, choice, player,
game) also have a sha256. The freeze and the run compute it again and refuse if one differs, before any score. The person who freezes the page computed the
same five values.

| Round | sha256 of the spots |
|---|---|
| 3-2 | `dfa441bd134d5a9fea6b0fb6dd7fd15dd964966e79d8a25af45d27c3fd7b32b1` |
| 3-5 | `28d3899d329c9867bfa2f3c668c918a0cad765d45ea584846c61900d9500b782` |
| 4-1 | `c185ac902401f36586f41e973e5ec3723eaae5bfa34924b6752a09d2f4cb6328` |
| 4-5 | `cdf7e3cf1fee2afeebb5dc3dbbde1f8cc3267dbf894440a9fe7eb5e56df50c65` |
| 5-1 | `a43ee8a1597efa799a65de0356f5479cf4eb59e179c943929609bb8f222bb344` |

## The round before

Rounds 3-4 and 4-4 are carousels and are not in the recordings.

| Round | Inputs from the end of | What is between |
|---|---|---|
| 3-2 | 3-1 | nothing |
| 3-5 | 3-3 | the carousel 3-4 |
| 4-1 | 3-7, against monsters | their loot |
| 4-5 | 4-3 | the carousel 4-4 |
| 5-1 | 4-7, against monsters | their loot |

- **Across a carousel** there is one income and one free gift of 2 experience, not two. The experience gained is 2 plus whole purchases of 4
  in 916 of 987 rounds from 3-3 to 3-5, and in 933 of 976 from 4-3 to 4-5.
- After a monster round the income has no gold for winning and none for the streak, as in our season rules.
- Everything a player buys between the two rounds, and in the round itself, belongs to the choice.

## Enough to judge a round

Fixed here, before any score. A round is judged only if it has:

1. at least **500 spots from 30 players**. At 4-2, 922 spots gave a 95% range of about 3.5 points on each side. If the range shrinks as usual with
   more spots, 500 would give about 4.8: just narrow enough to tell a gain of 5% from none.
2. for **each of the four choices, at least 30 spots from 10 players**, the same numbers a cell of the table needs.

If one is missing, the answer for that round is **"can't say yet"**: no score is computed, choices are not merged, and no other choice of groups is tried.
We knew the counts below when we set these limits. All five rounds have enough.

## Counts

| | 3-2 | 3-5 | 4-1 | 4-5 | 5-1 |
|---|---|---|---|---|---|
| Games | 993 | 993 | 993 | 993 | 993 |
| Round before missing | 3 | 3 | 2 | 6 | 32 |
| Not fully recorded | 3 | 3 | 3 | 11 | 3 |
| Already out | 0 | 0 | 0 | 0 | 9 |
| Unsure experience | 84 | 71 | 8 | 43 | 3 |
| **Used** | **903** | **916** | **980** | **933** | **946** |
| Players | 48 | 48 | 48 | 48 | 48 |
| level (players) | 489 (48) | 406 (44) | 284 (42) | 69 (30) | 138 (39) |
| roll (players) | 65 (27) | 143 (41) | 284 (43) | 480 (48) | 405 (46) |
| both (players) | 121 (37) | 58 (27) | 184 (44) | 60 (28) | 163 (41) |
| save (players) | 228 (44) | 309 (47) | 228 (42) | 324 (46) | 240 (42) |
| Level 8 or more | 0 | 0 | 35 | 589 | 647 |
| Reroll games | 896 | 714 | 228 | 245 | 274 |
| Answered by the table's own cell | 91% | 88% | 83% | 66% | 71% |

Rounds with unsure experience are left out, never guessed. **The result does not cover them.** The left-out rounds whose start we can read, against the used ones:

| Average | 3-2 | 3-5 | 4-1 | 4-5 | 5-1 |
|---|---|---|---|---|---|
| Level, used / left out | 5.3 / 5.5 | 6.1 / 6.4 | 6.8 / 7.0 | 7.5 / 8.0 | 7.7 / 8.4 |
| Gold, used / left out | 54.9 / 54.3 | 57.1 / 60.6 | 67.3 / 67.6 | 29.6 / 33.9 | 43.4 / 42.9 |
| Health, used / left out | 83.5 / 80.3 | 74.7 / 67.7 | 64.8 / 67.0 | 50.0 / 46.7 | 40.6 / 16.0 |

At 3-2 the unsure rounds also differ in the choice itself: 3 of 84 rolled, against 186 of 903 used ones.

## How it runs and is reported

- One command runs the five rounds in the order above. Each has its own model, table, settings and player groups. Nothing learned in one is used in another.
- It runs once. A second run is refused, also after a failure in the middle.
- **All five answers are reported together: passes, fails and "can't say yet", with the sentence "five rounds were tried".** No round is reported alone,
  and there is no average over the five.
- For each round we name the chance bands that were judged and those that were not (under 100 spots). We claim nothing for a band that was not judged.
- With five tries, one is more likely to pass by luck than with one. We do not change the mark for that; we say it next to the result.
- **Fail:** the table stays for that round. No tuning and no second try on these games. A pass in one round does not help another.
- Also shown for each round, not judged: the small model (level, missing experience and gold only) and players at level 8 or more, with the number of spots.
  At 3-2 and 3-5 nobody is at level 8. The reroll group is almost everybody at 3-2 and most players at 3-5, because it counts level 6 or less, so there it says little.

## Already seen before this page

- The whole 4-2 result, from the same games: a trial pass, error 19.5% lower, mostly from finer gold and experience.
- For these five rounds: the counts and checks on this page.
- **Not seen:** any score of the table or the model for these rounds. The new code was scored on made-up games only.

## Check of the fields, before the freeze

Code written apart from `choice.py` read the used rounds again in the original recordings, for the 924 of 993 games whose original is in that folder.

| | 3-2 | 3-5 | 4-1 | 4-5 | 5-1 |
|---|---|---|---|---|---|
| Rounds read | 840 | 850 | 911 | 869 | 879 |
| Same choice, level, missing experience, gold, streak, two-stars | all | all | all | all | all |
| Health differs | 1 | 9 | 3 | 8 | 1 |
| Pairs differ | 1 | 0 | 6 | 0 | 15 |

This time the writer of the code ran the check, with the reading code that another reader wrote for 4-2, extended to the new rounds.

Known small errors we keep, because the code must stay the 4-2 one:

- **Health** is 2 or 6 too low in those few games.
- **Pairs** is off by 1 in those few. A player who holds two item anvils of the same kind on the bench is read as holding a pair.
- **Level bought early:** some players are already one level higher in the first record of the round: 3 at 3-2, 127 at 3-5, 112 at 4-1, 43 at 4-5, 77 at 5-1.
  All of them are labelled "level" or "both". The input keeps the level before the purchase, as it should.
- **Gold** does not hold loot, carousel gold or sales. For players who saved, recorded gold minus ours, middle half: -2 to 2 at 3-2 and 3-5, -1 to 5 at 4-1,
  0 to 5 at 4-5, -1 to 4 at 5-1. Table and model get the same number.
- **"Level" is still the least certain label.** Experience that cost over 5 more gold than the player's gold fell: 133 of 452 at 3-2, 81 of 380 at 3-5, 91 yes and 168 no at 4-1,
  19 of 63 at 4-5, 42 of 129 at 5-1. They sold units, or got gold or experience for free. A one-off gift of 4 experience would look like a purchase.
