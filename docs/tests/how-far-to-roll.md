# Test page: once a challenger rolls, how far?

Written before any score was computed. Code: `lab/tftlab/rolls.py`. It becomes final when a second person freezes it by commit.
After that, the page, the code and the list of games cannot change, and all rounds run once, together.

**Question, for each round alone:** a challenger rolls in this round. Does a small model say **how many paid rolls** they make better than the middle number for the same level and gold?
It is about what players usually do. It cannot say what is better, and no final place is read. It also does not say whether they roll at all: that is the earlier test.

## What is judged

| Number | Meaning | Use |
|---|---|---|
| **Paid rolls** in the round | shop refreshes beyond the free one | **judged** |
| Gold left | the gold recorded at the end of the round | shown, not judged |

Rolls are judged because each one is counted. Gold left also moves with units bought or sold and experience bought, so it says less about the rolling itself.
The gold result has no pass or fail, whatever it is, and cannot save or sink a round.

## Games

- The same list of 993 open challenger games of patch period 19.2b that ended before 26 December 2026, 00:00 UTC. Its sha256 is
  `fac7fdeee11688caa782a1b2d3c8a5b852576df42dd446a7ab962181fb5172ab`.
- These games were used before, also for the tests of the choice at six rounds. So a pass is a **trial pass** until it holds on newer games.
- The rounds come from the same games and the same players. **They are not independent proofs.**

**Which games count in a round:** the player is still in the game, made at least one paid roll, and the end of the round before is fully recorded.
Rounds with unsure experience buys **stay in** this time: the rolls are counted all the same, and the inputs come from the round before.

**Fingerprint of the spots.** Each round's used spots (inputs, rolls, gold left, player, game) have a sha256. The freeze and the run compute it again
and refuse if one differs, before any score.

| Round | sha256 of the spots |
|---|---|
| 3-2 | `b12eb3d536eb5ddfd17700d009329f5cdde7d0edcd4535f5935b1b11caf8e154` |
| 3-5 | `aa50125782d9cf6ebda81a7366075c2de3cde4825af5f8ba585143916c5895cb` |
| 4-1 | `cae5d687e0668356fbf0fc2cf7fcfd9963cd14c76c1720f1363f69b3a8b73d9e` |
| 4-2 | `60f6d52d1274a5ebeb204cbf9002b9aa014d7c675cbda815af731038395c2f8f` |
| 4-5 | `9fc144f0d2c65849b0e2b169ae4cae5ff94ad8b08d754ee89f5fec2cd9ec15e4` |
| 5-1 | `46f74969dfd6f26e9d06b0366879806d5609eabd8f4a8d475f571e15d5e524eb` |

## Enough to judge a round

At least **300 rolling games from 30 players**. The 300 comes from the roadmap, the 30 from the five-round test. Less than that: **"no answer"**, and no score is computed.
We knew the counts when we wrote this. **3-2 and 3-5 get no answer. 4-1, 4-2, 4-5 and 5-1 are judged.**

| | 3-2 | 3-5 | 4-1 | 4-2 | 4-5 | 5-1 |
|---|---|---|---|---|---|---|
| Games | 993 | 993 | 993 | 993 | 993 | 993 |
| Round not in the recording | 2 | 2 | 2 | 2 | 12 | 32 |
| Already out | 0 | 0 | 0 | 1 | 0 | 9 |
| Did not roll | 801 | 785 | 519 | 235 | 421 | 381 |
| Round before missing or not fully recorded | 1 | 0 | 0 | 0 | 1 | 0 |
| **Rolled, used** | **189** | **206** | **472** | **755** | **559** | **571** |
| Players | 42 | 43 | 47 | 48 | 48 | 48 |
| Games of the five busiest players | 52 | 58 | 117 | 162 | 121 | 129 |
| Unsure experience, kept | 3 | 5 | 4 | 46 | 18 | 3 |
| Gold left unknown (only out of the gold part) | 0 | 0 | 0 | 3 | 8 | 23 |
| Exactly one roll | 24 | 31 | 33 | 40 | 68 | 30 |
| Paid rolls: middle (middle half) | 5 (2 to 8) | 4 (3 to 7) | 8 (4 to 13) | 9 (5 to 13) | 5 (2 to 8) | 7 (4 to 11) |
| Gold left: middle (middle half) | 32 (21 to 42) | 40 (22 to 50) | 32 (12 to 50) | 11 (2 to 29) | 5 (1 to 19) | 10 (2 to 24) |
| Answered by the table's own cell | 116 | 60 | 321 | 523 | 324 | 278 |

## What the predictors may see

The spot as it is **when the round begins**, before the first roll. It is built by `choice.py`, the file frozen for the 4-2 test, unchanged: level and missing experience,
gold rebuilt from the round before plus income, health, streak, two-stars and pairs. Its limits are on `choice-at-4-2.md` and `choice-at-five-rounds.md`.

- **Not known: what they did in the round before the first roll.** A player who first bought experience had less gold to roll. No record gives that order, so it is not an input.
- Never an input: anything recorded in the round or later, gold left, the number of rolls, experience bought, the player's name, the final place.
  A test changes every value of the round and later, and fails if one input moves.
- That the player rolls at all **is** taken as given. So this answers "once you roll", nothing else.

## The two predictors

**The table (baseline).** The middle number of rolls among the training players, for the same level and the same gold band of 10 (80 and more together).
With fewer than 30 games or 10 players it uses the level alone, and if that is also too small, every rolling game of the round. It has no setting.

**The model.** One straight-line rule fitted for the middle number (scikit-learn 1.5.2, `QuantileRegressor`, quantile .5, `highs`), with a penalty on large weights.
Its 14 columns are those of the 4-2 model, scaled on the training players. Penalty: .003, .01, .03, .1 or .3. It never says less than one roll, or less than 0 gold.

## How it runs

- Seed 42; the five player groups and the redraws are made as in the 4-2 test. Whole players only; each group is predicted by a table and a model that saw none of its players.
- The penalty is chosen inside the training players only, by four player groups, taking the smallest average miss.
- **Miss:** the distance between the number said and the real number of rolls. Gain = 1 − the model's total miss / the table's total miss.
- **95% range:** ten thousand redraws of whole players, of the predictions already made. The models are not trained again in each redraw.
- **Without the five busiest players:** they are removed, and everything is trained and predicted again.
- One command runs all six rounds, each with its own table, model and settings. It runs once; a second run is refused, also after a failure in the middle.

## Pass mark: all three parts

1. The average miss is at least **5% smaller** than the table's.
2. The 95% range of the gain is above zero.
3. Without the five busiest players, the gain is still above zero.

**Fail:** one part fails, the round fails, and the table's middle number stays for it. No tuning and no second try on these games.

## How it is reported

- **All six answers together: trial passes, fails and "no answer", with the sentence "four rounds were judged".** No average over the rounds.
- With four tries, one is more likely to pass by luck than with one. We say it next to the result.
- Next to each gain stands the average miss itself, in rolls, for both. 5% of a miss of four rolls is only a fifth of a roll. If a pass is that small, we say so.
- Also shown, not judged: gold left with the same numbers; the small model (level, missing experience and gold only), to see if a gain is only finer gold;
  level 8 or more and level 7 or less; unsure experience; games with exactly one roll; the table's cells with the middle half of rolls and of gold left;
  and how often an unseen player lands inside the table's middle half.
- A sentence for Marwen, if used, is a range ("challengers here usually stopped between N and M gold"), marked as usual, not better, and only after the game.

## Already seen before this page

- The results of the tests of the choice at 4-2 and at the five other rounds, from the same games.
- The counts on this page, which include how rolls and gold left spread over a whole round.
- **Not seen:** any miss of the table or the model, or how rolls depend on any input. The code was scored on made-up games only.

## Check of the fields, before the freeze

Read again in the original recordings, for the 924 of 993 games whose original is there, by the writer of the code:

| | 3-2 | 3-5 | 4-1 | 4-2 | 4-5 | 5-1 |
|---|---|---|---|---|---|---|
| Rounds read | 177 | 197 | 452 | 712 | 520 | 532 |
| Same number of rolls and same gold left | all | all | all | all | all | all |
| Rolls equal to the number of shops recorded, minus the free one | 177 | 193 | 445 | 702 | 515 | 529 |

The shops are recorded apart from the counter, so the two agree on their own in at least 97% of rounds. We keep the counter in all of them.

Known small errors we keep:

- **More rolls than the gold at the start pays:** 1 at 3-2, 3 at 3-5, 1 at 4-1, 29 at 4-2, 87 at 4-5, 34 at 5-1. Our gold has no loot, no sales and no gold from the carousel. Table and model get the same number.
- A locked shop gives no free refresh, so one paid roll can be missed, and a game with one such roll counts as "did not roll".
