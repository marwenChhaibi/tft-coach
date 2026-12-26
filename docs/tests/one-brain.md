# Test page: one plan for the whole round

Written before any score was computed. Code: `lab/tftlab/join.py`. It becomes final when a second person freezes it by commit.
After that, the page, the code and the list of games cannot change, and everything runs once, together.

**Question:** when the tested parts are joined into one plan that the gold in hand can pay, does the plan end **closer to what the real player had one round later**
than the simple tables joined by the same rules?
It is about what players usually do. It cannot say what is better, and no final place is read.

**This is not yet a full-game brain.** It plans one round, at six fixed rounds: 3-2, 3-5, 4-1, 4-2, 4-5 and 5-1. What is missing is counted near the end.

## Which part is used where

Only what each part earned in its own test. Everything else is the simple table, **on both sides**.

| Part | Model | Simple table on both sides |
|---|---|---|
| Level, roll, both or save | 3-2, 3-5, 4-2, 4-5, 5-1 | 4-1 |
| How far to roll | 4-1, 4-2, 4-5, 5-1 | 3-2, 3-5 |
| Which units to buy | stages 2 to 5, so all six rounds | from stage 6, never reached here |
| Who holds a new item | nowhere | everywhere |
| How much experience, what to sell, gold from nowhere | no tested part exists | **fixed rules**, below |

The **brain** uses this table. The **joined tables** (the baseline) use the simple table of each part everywhere. Both go through the same steps, the same fixed rules and
the same random numbers. Only the tested parts differ.

## Games

- The same list of 993 open challenger games of patch period 19.2b that ended before 26 December 2026, 00:00 UTC. Its sha256 is
  `fac7fdeee11688caa782a1b2d3c8a5b852576df42dd446a7ab962181fb5172ab`.
- **These games were used in every earlier test of the parts, and the parts were chosen by those results.** So a pass is a **trial pass** at most.
- The rounds come from the same games and the same players. They are not independent proofs.

**Fingerprints.** The freeze and the run compute these again and refuse if one differs, before any score.

| What | sha256 |
|---|---|
| 3-2 | `7d5cc2b543158b546e7f3479196e7d9d615290b3cc127c6b2c02adca353c3687` |
| 3-5 | `9361cefbec9428bddc5bd0ec0022c90aa2ea9635e187723e53b787a7bb0a9143` |
| 4-1 | `fcb5311a51c87eab6bd430a60110a3dcea95b3df069b031bc291f272044a1fd8` |
| 4-2 | `2c0aa770c5d4e9db3d2566808cfaf11dc3bde6e54c62fdc490b4b0cd274ed599` |
| 4-5 | `f089007bf8fa8fae362848c93da5c4eab31f0c04c7880adf147d1572d22600ef` |
| 5-1 | `b7c79ad805fedaaab708562068c4b4e8f7402a9e687db69338c261ec3ba7a2ce` |
| offers | `7f0b609a93d490bd40e2428470ae0a82545e25d76fad95fb12fcd5c18b907589` |
| items | `2406405807c916bf731018465de3c6318acd4a1618923e90ec2ce8ba421f979e` |
| facts | `0e12aaaa60be38db41c042dfaa7aff12c547de3f9aa6312a70ef0c31dfbef5df` |

The rounds hold the judged spots and all that the parts learn from. The facts are unit prices, unit traits and how often each player was offered each unit.

## Which rounds are judged, and how often a round cannot be rebuilt

A round is judged when the player is still in the game, the end of the round before is known, the original recording exists and its first shop shows five known units,
and level, gold and rolls at the end are known. Rounds with unsure experience buys **stay in**: level, gold and rolls are recorded all the same.

| | 3-2 | 3-5 | 4-1 | 4-2 | 4-5 | 5-1 |
|---|---|---|---|---|---|---|
| Games | 993 | 993 | 993 | 993 | 993 | 993 |
| Round not in the recording | 2 | 2 | 2 | 2 | 12 | 32 |
| Already out | 0 | 0 | 0 | 1 | 0 | 9 |
| Start not fully recorded | 4 | 4 | 3 | 3 | 4 | 3 |
| End not fully recorded | 1 | 0 | 0 | 3 | 10 | 29 |
| No original recording | 69 | 69 | 69 | 69 | 68 | 64 |
| No shop recorded, or the round twice | 1 | 0 | 0 | 2 | 5 | 1 |
| First shop without five known units | 7 | 4 | 5 | 6 | 3 | 5 |
| **Judged** | **909** | **914** | **914** | **907** | **891** | **850** |
| Players | 48 | 48 | 48 | 48 | 48 | 48 |
| Unsure experience, kept | 77 | 67 | 8 | 62 | 38 | 3 |
| Without the five busiest players | 708 | 712 | 711 | 708 | 698 | 664 |

**5,385 rounds from 918 games are judged.** Of 5,958 possible ones, 573 (9.6%) cannot be used, 408 of them because the original is missing.

**A real round can be replayed only roughly.** Rebuilding the real end gold from the start, the rolls, the experience and the buys gives exactly the recorded gold in
1 to 11% of rounds, and within 2 gold in 12 to 29%. The rest is loot, sales and the carousel, which the recording does not list. So the plan is compared with
**where the real player ended**, never step by step.

## One plan, step by step

1. **What.** The likeliest of the four choices. **How far.** If it rolls: the predicted number of paid rolls, rounded, at least one.
2. **Experience first**, if the plan levels. How much is a fixed rule. Never past the next level, never more than the gold in hand pays. No record says whether players buy
   experience before or after rolling, so first is a rule, not a finding.
3. **The first shop is the real one.** The player sees it when the round begins. That a unit was bought from it is never read.
4. **Buying.** For every unit shown, the buying part gives a chance, and a random number decides. It is bought only if the gold in hand pays and there is room.
   The buying part sees the gold it was trained with (start, minus rolls and buys, without experience). The gold in hand, which decides, counts everything.
5. **Rolling.** 2 gold, a new shop, back to 4, until the planned number is reached or less than 2 gold is left.
6. **Selling**, by the fixed rule.

**Later shops are made up, never the real ones.** The cost of each unit is drawn with the published odds for the level held. The unit is then drawn by the copies left in the pool:
all copies of that unit minus the ones this player holds. In the draw are the regular units, 14, 13, 14, 13 and 8 per cost, taken as the ones offered most to the training players, and any
other unit this player already holds. A unit held nine times is not offered. **What the seven others hold is not known**, so it is not in the draw.

**21 plays per plan**, with other random shops each time. The answer is the middle level, the middle gold and the middle number of rolls. Both sides get the same random numbers.

## The fixed rules

These are **rules we wrote down, not tested parts**. They are the same on both sides. Their numbers are middle numbers of the training players of that round, learned again for each group.

- **How much experience.** A player who levels buys the middle part of the experience still missing for the next level, for their level (30 games and 10 players, otherwise the whole round). Rounded up to whole
  purchases. Over all games that is all of it, except level 7 at 4-1 (57%) and level 8 at 4-5 (41%).
- **Selling.** Only units that are not on the board and have fewer than three copies. Fewest copies first, then the cheapest, one copy at a time, for the price paid.
  Units on the board are never sold. It is used (a) for one place, when a wanted unit has no room, and (b) after the last shop, until no more spare places are used than the middle
  training player's: 3 beyond their level, at 5-1 only 2.
- **Room.** Board and bench together: level plus 9 places. Three copies count as one. Things without a price take a place. Four starts are already above that; there the start is the limit.
  Not modelled: buying the two last copies of a three with a full bench.
- **Gold from nowhere** (loot, carousel, and what the record cannot explain): **never spent**. The middle amount, 3 to 5 gold, is added to the end gold only, because the real player has it too.

| Gold from nowhere | 3-2 | 3-5 | 4-1 | 4-2 | 4-5 | 5-1 |
|---|---|---|---|---|---|---|
| Middle | 3 | 4 | 3 | 5 | 5 | 3 |
| Middle half | 0 to 8 | 2 to 5 | 1 to 7 | 1 to 13 | 4 to 8 | 1 to 8 |
| Highest 5% from | 21 | 10 | 22 | 36 | 15 | 25 |

So the gold can never be right to the coin, for either side.

## Is every plan allowed?

Every play writes a log. Other code plays each log again and checks: gold never below zero, prices right, experience paid and not past the next level, five units per shop, only costs that
the level can see, only units that can be offered, nothing bought that was not shown, no unit of the board or upgraded unit sold, never more places than there are, and the same end.
**One plan that breaks one rule, in 21 plays or in the run without the busiest players, and the whole test fails.**

## Unseen players, from start to end

- Seed 42. The players are split into five groups **once, for all parts together**. For each group, every part, its settings, the fixed rules' numbers and the regular units are learned from
  the other four groups only. A judged player is in none of them.
- The settings of each part are picked inside the training players, as in its own test, from the same lists.
- One exception, a fact and not a habit: unit prices and traits are read from all games.
- The predictors and their inputs are the frozen files of the earlier tests, unchanged. The run refuses if one of them differs.

## How the three numbers are weighed

- **Miss:** the distance between the plan's number and the real one, for level, gold and rolls.
- **Gain per number** = 1 − the brain's total miss / the joined tables' total miss, over all six rounds.
- **Joined gain = the plain mean of the three gains.** One third each, whatever their size in coins or rolls.
- **95% range:** ten thousand redraws of whole players, of the plans already made.
- A good part cannot hide a bad one, because each number also has to stand alone, below.

## Pass mark: all six parts

1. Every plan is allowed.
2. The joined gain is at least **5%**.
3. The 95% range of the joined gain is above zero.
4. **Level, gold and rolls each alone:** a gain of at least **2%**, with its 95% range above zero.
5. No round is clearly worse: no round's joined range lies wholly below zero.
6. Without the five busiest players, with everything learned again, the joined gain and each of the three are still above zero.

**Why 2% and not only the range.** We ran the whole comparison nine times on shuffled answers, where nothing can be learned. The joined gain lay between -1.0% and +1.2%, a single
number between -2.0% and +1.8%. Yet the range of a single number was above zero in 7 of 27 cases, and in one run for all three at once. The range shows how the gain changes with
the players, not how much luck is in the training. So the range alone would let luck through. In none of the nine runs would this mark have been passed.
Part 5 can also fail by luck: in 6 of the nine runs at least one round lay wholly below zero. We keep it, it only makes the mark harder.

**Pass:** a trial pass, for these six rounds, one round ahead. **Fail:** one part fails, everything fails, and the parts are not joined for any use. No tuning and no second try on these games.

## Shown, not judged

- **The board one round later:** the part of the real board that is also on the planned one, for both sides, next to the board left as it was. The board is only a fill-in rule: the
  units of the round before stay, and free places go to the bench units with most stars, then the dearest.
- **Items one round later:** how often the item table's first unit on the planned board is the one that really got the new item. That the item appeared is taken from the real round.
- Each round apart; sure experience only; how far each side leans above or below; how much the end gold moves with the drawn shops.

## What is still missing for a full game

| Missing | How much |
|---|---|
| Rounds | These games have 25 recorded rounds from 2-1 on (middle; 8 to 32). **We cover six of them.** 5,385 of 24,224 recorded rounds, 22% |
| A chain of rounds | Each plan starts from a real position. No plan starts from the end of another plan, so errors never add up here |
| Parts that failed, or are not tested | Who holds the item (failed), direction of the comp (waits), who stands on the board, how much experience, what to sell, when to build an item, buying from stage 6 |
| Not in our data in usable form | Positions, augments, carousel, scouting, what the others hold |
| Fights and health | Not here |

## Size, time and memory

**This is a simulation.** 5,385 rounds, 21 plays each, for two sides, are 226,170 played rounds. Without the busiest players 4,201 rounds are played again, 176,442 more. **402,612 in all.**
It runs only when the PC is idle: no game and no input for ten minutes. No network, 2 processors, at most 3 GB.

Measured with shuffled answers, the whole run: **5 minutes 14 seconds, 870 MB**, of which 21 seconds for reading. All 402,612 plays were allowed. The answer was "fail", as it should be.
The other eight shuffles ran without the last part (without the five busiest), 226,170 plays each, all allowed too.

## Already seen before this page

- The results of all earlier tests of the parts, from the same games.
- The counts on this page, which include how gold, experience and spare units spread over all players together.
- **Not seen:** any miss of the joined brain or the joined tables. The code was only run on made-up games and on shuffled answers.
