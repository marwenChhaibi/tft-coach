# Test page: how good is this spot?

**FROZEN on 27 December 2026 by a second person (KARIM), by the commit that holds this line. Not run.** No model was fitted on real games and no input was compared with a final place for this page.
The code is `lab/tftlab/value.py`. From here on nothing changes, and all six rounds run once, together.

**Question, for each round alone:** does the whole spot (gold, streak, board, stars, items, pairs) tell us more about the final place than health, level and health
rank do, for players the model never saw?

A pass says how such spots **usually ended** for challengers. It does not say that any choice gains places.

## What exists already

Stage 1 (`lab/tftlab/stage1.py`) has a place model. It gives one expected place, not a spread. It was judged once, on later games, not on unseen players.
It reads the board through a score learned from fights, so stars and items cannot be named, and it does not read pairs or the other players' health.

| Stage | Off by, in places: stage 1 | Health and level only | Part of the differences explained: stage 1 | Health and level only |
|---|---|---|---|---|
| 2 | 2.25 | 2.23 | none | none |
| 3 | 2.22 | 2.23 | 1% | 0% |
| 4 | 1.94 | 2.06 | 24% | 14% |
| 5 | 1.42 | 1.54 | 52% | 43% |

We know these numbers, and they come from the same store and patch as the games below. They make us expect little or nothing at 3-2 and 3-5. We keep both rounds, because an
honest "I don't know" there is an answer the bot needs.

## Games

- The same list of 993 open challenger games of patch period 19.2b that ended before 26 December 2026, 00:00 UTC. Its sha256 is
  `fac7fdeee11688caa782a1b2d3c8a5b852576df42dd446a7ab962181fb5172ab`.
- They were used in every earlier test, and stage 1 has already read final places from this store. So a pass is a **trial pass** at most.
- Locked games, games from 26 December on and the user's own games are not read.
- One spot per game and round. The six rounds come from the same games and players. **They are not six independent proofs.**

| | 3-2 | 3-5 | 4-1 | 4-2 | 4-5 | 5-1 |
|---|---|---|---|---|---|---|
| Games | 993 | 993 | 993 | 993 | 993 | 993 |
| Round before missing | 3 | 3 | 2 | 2 | 6 | 32 |
| Round before not fully recorded | 3 | 3 | 3 | 3 | 10 | 3 |
| A unit without a known price | 10 | 7 | 10 | 8 | 9 | 8 |
| Fewer than half the units the level allows | 0 | 0 | 0 | 1 | 0 | 0 |
| Player already out | 0 | 0 | 0 | 1 | 0 | 9 |
| **Used** | **977** | **980** | **978** | **978** | **968** | **941** |
| Players | 48 | 48 | 48 | 48 | 48 | 48 |
| Without the five busiest players | 761 | 764 | 761 | 762 | 754 | 736 |
| Rarest place: games (players) | 80 (34) | 80 (34) | 80 (34) | 79 (34) | 71 (33) | 51 (27) |
| Level 8 or more | 0 | 0 | 36 | 217 | 625 | 644 |
| Health, middle half | 74 to 94 | 62 to 87 | 51 to 80 | 44 to 75 | 35 to 64 | 26 to 54 |
| Finished items on the board, middle half | 2 to 3 | 3 to 5 | 4 to 5 | 4 to 6 | 6 to 8 | 7 to 9 |

Players who are already out have no spot: they show as "already out", or their recording simply stops. So 5-1 speaks only about players still in the game.
**5-1 only just has enough:** its rarest place has 51 games, and 50 are needed.
Rounds with unsure experience buys stay in: here the buy is not the question.
The units without a known price are units of the older set that show up in ten of these games. Their games are left out rather than counted at the wrong price.

Over all 993 games the places 1 to 8 have 183, 190, 133, 139, 98, 88, 80 and 82 games.

**A round is judged only if** it has 500 spots from 30 players, and every place has 50 games from 20 players. All six have that. Otherwise the answer is "can't say yet".

## What may be known

Only the end of the round before, and what surely arrives before the choice: income and the free 2 experience. The same moment as in `docs/tests/choice-at-4-2.md` and
`docs/tests/choice-at-five-rounds.md`, read by the same frozen code except for the three repairs below.
**One value comes from the round itself: the player's own health at its start.** It is set before the choice. Nothing else recorded in the round is an input.

| Fact | In the baseline | In the full model |
|---|---|---|
| Health, and health squared | yes | yes |
| Level | yes | yes |
| Health rank: the part of the other recorded players who have more health | yes | yes |
| Experience still missing for the next level | | yes |
| Gold before the choice, and gold above 50 | | yes |
| Streak, wins and losses apart | | yes |
| Board value: what its units cost, copies counted | | yes |
| Units on the board compared with the level | | yes |
| Two-stars; three-stars | | yes |
| Finished items on the board; loose components | | yes |
| Pairs | | yes |

- **No unit, trait or comp name is an input.** This test cannot rank comps.
- **Health rank is in the baseline on purpose.** Being ahead of the lobby says a lot by itself. If only the full model had it, a pass could mean no more than that.
  In about 10% of games one to four of the seven others are not in the recording. The rank uses those that are.
- **Level** is the level after the free 2 experience.
- **Gold** is the recorded gold plus base income, interest and streak gold, also after monster rounds, which neither add to a streak nor break it. Loot, sold units and gold from traits or augments are not in it.
- **Board value** counts three copies to a star. Special units without a shop price count as 0. The same unit in another form is the same unit.
- **Finished items** are those on the board, not on the item bench. Emblems, radiant items and artifacts count. Items a trait hands out do not. Thief's Gloves count once.
- **Loose components** are those on the item bench only. Components already on a unit are counted nowhere.
- **After a carousel** (3-5 and 4-5), the unit and the item just picked are not known yet.
- Left out: augments (not recorded), positions, the opponents' boards, and how strong the lobby is.

## The two predictors

- **Full model:** an ordered logistic regression. It has seven dividing lines between the eight places and one weight per fact, so it always gives eight chances that add up to 1.
  Pulling weights to zero acts against a sum over the games, so it matters less with more games.
- **Baseline:** the same model with the baseline's facts only.
- **Floor:** 1 in 8 for every place.
- One model per round. Facts are put on one scale with the training players only. One setting, how strongly weights are pulled to zero, picked from .003, .01, .03, .1, .3 and 1
  inside the training players, for each predictor apart.
- **Unseen players:** seed 42, whole players in five groups, dealt as in the 4-2 test. A judged player is in none of the games its model learned from. Settings use four groups inside the
  training players.
- **Every place counts alike.** Players mostly record their good games: 38% of these places are 1st or 2nd, where 25% would be normal. Each game is weighted by how rare its place is among
  the training players, in learning and in judging. This corrects the mix of places. It cannot correct for *which* 7th places a player chose to record.
  The result without weights is shown beside it, not judged.

## The error

The **ranked probability score**: for each line "in the top k", k from 1 to 7, the squared distance between the stated chance and what happened, averaged. Being wrong by one place
costs less than being wrong by five. Plain log loss is shown beside it, not judged.

## Pass mark, for each round alone

All six parts, looked at once:

1. The full model's error is **at least 5% lower** than the baseline's.
2. The 95% range of that gain lies **above zero**. Ten thousand redraws of whole players, seed 42.
3. Its error is also lower than the **floor's**, range above zero.
4. "Top four or not" is right **at least as often** as the baseline's. A stated chance of 50% or more counts as "top four". Games are weighted as above.
5. Without the five busiest players, learned and judged again, the gain is still above zero.
6. **The chances are honest.**
   - Top four: in every band of 20 points (0 to 20%, 20 to 40% and so on) with 100 spots or more, the average stated chance and the real part differ by 10 points at most.
     The 100 are counted as plain games; the averages are weighted. If no band has 100, this part fails.
   - The spread: for every spot, take the shortest run of places that holds at least 80% of the stated chance. The real place falls in it as often as stated, within 5 points.

**Two differences from track A, chosen before any score.** Bands of 20 points instead of 10: with about 100 weighted spots a band, chance alone moves the result by about 5 points, so a perfectly
honest model would often fail one of many small bands. And "top four or not" replaces the top guess, because the likeliest of eight places is a poor summary of a spread.

The 5% is our own choice of a gain worth having, as in track A. Stage 1's squared error was about 12% lower at stage 4 and 16% at stage 5, but 1% or less before. That was another error, an easier
baseline, and partly players it knew, so it is no forecast.

## What the bot may say afterwards

| Result for a round | The bot says |
|---|---|
| Pass | The spread of places for this spot, marked "trial" and "usual, not caused by" |
| Fail, but the baseline beats the floor (range above zero) | Only the baseline's spread: "from health and level alone". No word on the rest of the spot |
| Neither beats the floor | "I don't know: at this round the spot says too little about the final place" |

Whatever the round, the bot also says "I don't know" for a spot when fewer than 30 training games from 10 players have its level, or when the shortest run of places holding 80% covers seven
places or more. How often this happens is reported, for the full model.

## How it runs and is reported

- The redraws keep the learned models and only redraw the judged players. So the ranges are somewhat too narrow.
- One command, six rounds, once. A second run is refused, also after a failure in the middle.
- All six answers are reported together, with the sentence "six rounds were tried". No average over the six, and no round reported alone. With six tries, one can pass by luck.
- **Fail:** no tuning and no second try on these games. If 4-2, 4-5 and 5-1 all fail, C1 stops and C2 does not start. "Can't say yet" is not a fail.
- Also shown, not judged: the gain of each group of facts (gold and experience, streak, board and stars, items, pairs) when it alone is added to the baseline. **These may not be used as reasons.**
  Reasons need their own page, C2.
- Docker without network, small container, no game open. No simulation, no fight model.

## What a pass would not mean

- **Not a cause.** Good players have stronger boards and also finish higher.
- **Not a judgement of a choice.** The page never compares what players did next.
- **Not every player.** It describes challengers who record their games, 48 of them. The ten busiest give 38% of the games.
- **Not a new patch.**

## The field check, 27 December

Someone who did not write the code read every fact again from the original recordings, with their own reader: 924 games, 5,422 spots. No place was compared.

- **The other players' health is from after the fight of the round before.** No round had an old or mixed value. The next round starts with the same values. So nothing from later leaks in.
- **Two facts failed and were repaired, not removed.** Health is the baseline, so it could not be taken out.
  - **Gold** was 1 too high, sometimes 2, after most won fights against players at 3-2, 3-5, 4-2 and 4-5. The recorded gold already holds the gold for the win, and the frozen reader adds it again.
    This page now adds no gold for the win.
  - **Gold** was also 1 to 3 too low after the monster rounds: in 639 of 978 spots at 4-1 and 594 of 941 at 5-1. The frozen reader pays no streak gold there, but the recordings show it is paid.
    This page now pays it. **The earlier choice tests have both gold faults.** Their files are frozen and were not changed.
  - **Own health** was off in 33 spots, mostly 2 or 6 too low, and nine players already out were used at 5-1 and one at 4-2. It is now the health the round starts with.
- **Pairs:** in 2 spots, special units without a price counted as a pair. They no longer do.
- Level, experience, streak, two- and three-stars, items and components had no difference. Board value agrees with the recording's own number in 5,386 of 5,410 spots. The other 24 are not explained.
- **After the repairs** the same reader compared all 15 facts again: no differences in any round, no player already out is used, and own health at the round's start is from before the fight in every spot.
- **Gold has no direct second source:** the recordings do not hold it at the start of a round. The reader worked back from the end of the round, in quiet spots only.
  The most common gap at 3-2, 4-1, 4-2 and 5-1 is 0. At 3-5 and 4-5 the carousel hides it, except where one new unit was kept: there it is 0 too (70 of 101 and 18 of 55).
- Not checked: the 69 games without an original recording, the final place against a second source, and the streak where a result is missing.

## Fingerprints

sha256 of the spots of each round. The code compares them before freezing and before judging.

| Round | sha256 |
|---|---|
| 3-2 | `5af9f9cb460630910edab6d5b8811f7a5566354b303e4b486fae4addb90c6247` |
| 3-5 | `e616bd6c598457994f98f1e5e7b8bb9c4d6c80b117665154035f2f6dce8ad979` |
| 4-1 | `b633580eb2438ab23a37016391ec86017d5192ea6580e228979e725ab7663d4e` |
| 4-2 | `2aa6c67e3f9d022abea5587772e0d32fbfc8ffb3f6851781323b0cdeb20231fb` |
| 4-5 | `ab0f7a0147eb856ef419fe6857dc52858c31cbec1ca24d8d05c2fa5102ae5bcb` |
| 5-1 | `d49c137f699c36b34dfe6f73db6320d614395feea2bb1c7281aee5d793bf1ff5` |

Frozen with this page: `value.py`, `choice.py`, `choices.py`, `holders.py`, `fights.py`, `season.py`, `shop.py`, `costs.py`, `patches.py`, `lock.py` in `lab/tftlab/`, and `tftcoach/metatft.py`.

## The second person's check, before the freeze

- All six fingerprints and every count in the tables were computed again and match.
- A second reader, written apart from this code, read all 5,822 spots: 0 differences in any fact.
- Changing the asked round itself (all but the health it starts with), every later round and the final place moved 0 of the 5,822 spots.
- A judged player's own places never changed what was predicted for them (3-2, 4-2 and 5-1).
- **Made-up places, nothing to learn beyond health, level and rank:** 0 passes in 6 rounds x 31 tries.
- **Made-up places, a strong effect** (error about 10 to 16% lower): 59 passes in 60. **A weaker one** (about 3 to 6% lower): 14 passes in 60.
  So a round that fails may still hold a small real effect. A fail means "not shown to be big enough", never "it does not matter".
- Not solved, only known: two of the players can have been in the same lobby, so their spots are not fully apart. The redraws are by player.

No model was fitted on real places for any of this.

## Left to do

1. `freeze` with the id of this commit.
2. A written OK for the single run.
