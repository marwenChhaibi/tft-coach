# Test page: level, roll, both or save at round 4-2

Written before any score was computed. Code: `lab/tftlab/choice.py`. It becomes final when a second person freezes it by commit.
After that, the page, the code and the list of games cannot change, and the test runs once.

**Question:** does a small model say what a challenger will do at 4-2 better than a simple table by level and gold?
It is about what players usually do. It cannot say which choice is better, and no final place is read.

## Games

- Open challenger games of patch period 19.2b that ended before 26 December 2026, 00:00 UTC. No locked game.
- The list of 993 ids is saved in `data/lab/choice/games.json` (private). Its sha256 is
  `fac7fdeee11688caa782a1b2d3c8a5b852576df42dd446a7ab962181fb5172ab`. The freeze and the run refuse any other list.
- All 993 games were used before, for drafts of rules and for simulator checks. So a pass stays a **trial** until it holds on newer games.
- Each recording comes from a different lobby. Players are the only thing two games share.

## What each choice means

The choice covers all of round 4-2, including what is bought during the fight.
Experience bought = experience gained from the end of 4-1 to the end of 4-2, minus the 2 free ones. One purchase gives 4.
A paid roll is a shop refresh beyond the free one.

| Choice | Experience bought | Paid rolls |
|---|---|---|
| level | at least one purchase | none |
| roll | none | at least one |
| both | at least one purchase | at least one |
| save | none | none |

- "level" means buying experience, even when the next level is not reached. That happens in 30 of the 403 spots below level 8 with a purchase.
- **Players already at 8 or more when 4-2 begins** stay in, with the same rules: for them "level" means buying towards 9 or 10. There are 192: 8 bought experience, and 4 of those reached the next level. They are also reported apart, not judged.
- A level that comes from the 2 free experience alone is not a purchase. It happens in 21 spots; the inputs already hold the new level.
- **A single paid roll counts as a roll.** That is 38 spots. There is no "small roll" choice.
- Some games have a level bar 2 shorter than usual (58 for level 7, not 60). The length is recorded at 4-1, and we use it.
- **Unsure experience:** when the experience bought is below zero or not a multiple of 4, we cannot say what was done. The round is left out, never guessed.

## Rounds left out: 71 of 993

| Reason | Games |
|---|---|
| No round 4-1 and no round 4-2 in the recording | 2 |
| Already out of the game when 4-2 began | 1 |
| 4-1 not fully recorded (no board) | 3 |
| Unsure experience | 65 |

993 against 991: the 2 games without 4-1 and 4-2 are the whole difference (one recording stops at 3-2, one has a hole there).
993 − 2 − 1 − 3 − 65 = **922 games from 47 players**. Every id left out is saved with its reason in `data/lab/choice/left-out.json` (private).

**Could the unsure ones be labelled from the level reached?** Only partly. Using the recorded length of the level bar settled 18 of
the first 83. For the other 65 the level does not tell: 33 went up a level, but these games gain extra experience from something
that is not recorded, and that can give a level too. The other 32 did not go up at all. They stay out.

These 65, from 27 players, **do look different** before the choice:

| At the start of 4-2 | Used (922) | Unsure (65) |
|---|---|---|
| Level 6 or less | 21% | 3% |
| Level 7 | 59% | 58% |
| Level 8 or more | 21% | 38% |
| Reroll games (defined below) | 23% | 8% |
| Average gold | 55.9 | 59.0 |
| Average health | 59.6 | 57.5 |
| Paid rolls in 4-2 (known for both) | 77% | 71% |

**So the result does not cover these spots**, and they lean towards richer, higher-level players. The table shown to Marwen says so.

## What the predictors may see

Everything comes from rounds before 4-2, plus what is certain to arrive before the choice.

| Input | From | Why the timing is safe |
|---|---|---|
| Level, and experience missing for the next | end of 4-1, plus the 2 free experience | The recorded 4-1 level is before the free experience: where those 2 give a level, 4-2 starts one level higher, in 17 of 17 |
| Gold | gold left at 4-1, plus the gold for winning 4-1, income, interest and streak | Fixed game rules. Loot, sales after the fight and augment gold are not in it |
| Health | after the 4-1 fight | It dropped in all 467 lost fights, and equals the health 4-2 starts with in 986 of 991 |
| Streak | fights up to and including 4-1 | Results of finished fights |
| Two-stars and pairs | board and bench at 4-1 | Of 2,261 units first bought in 4-2, only 12 names were already in the 4-1 record |

Loose components are **not** an input: nothing shows whether they were there before the choice.

Never an input: anything recorded at 4-2 or later, the player's name, the final place, the augment (not recorded).
A test changes every 4-2 and later value, and the place, and fails if one input moves.

## The two predictors

Both get the same rebuilt gold and the same level.

**The table (baseline).** Shares of the four choices among the training players, for the same level and the same gold band of 10
(0 to 9, 10 to 19, and so on; 80 and more together). With fewer than 30 games or 10 players it uses the level alone, and if that is also too small, all of 4-2.
Each share is pulled a little towards the wider group, by 1, 4 or 16 pretend games, so no chance is ever zero.
With all 922 games, 69% of the spots are answered by their own cell.

**The model.** One multinomial logistic regression with a penalty on large weights (scikit-learn 1.5.2, `newton-cg`).
Its columns, each scaled on the training players: level 6 or less, level 8 or more, gold, gold above 50, gold for each of those two
level groups, price of the next level, whether it can be paid, gold left after paying it, health, streak, length of the streak,
two-stars, pairs. Penalty setting C: .003, .01, .03, .1, .3 or 1.

## How it runs

- **Seed:** 42, everywhere.
- **Five player groups:** whole players. The busiest are dealt first, each to the group with the fewest games so far; equal counts are ordered by a hash of the seed and the player. They hold 183, 184, 184, 185 and 186 games.
- Each group is predicted by a model and a table that saw none of its players.
- **Settings** (C, and the table's pretend games) are chosen inside the training players only, by four player groups made the same way, taking the lowest error.
- **Error:** log loss, averaged over spots. Gain = 1 − model's error / table's error.
- **95% range:** 10,000 redraws of whole players, with replacement, of the predictions already made. The gain is worked out again each time; the range runs from the 2.5th to the 97.5th percentile. The models are not trained again in each redraw.
- **Without the five busiest players:** they are removed (196 games), and everything is trained and predicted again.

## Pass mark: all five parts

1. The gain is at least 5%. (Our own choice of a gain worth having, not from a source.)
2. The 95% range of the gain is above zero.
3. The model's top guess is right at least as often as the table's.
4. Without the five busiest players, the gain is still above zero.
5. When it says 70%, it happens about 70% of the time. All chances for the four choices are put together in ten fixed bands:
   0 to under 10%, 10 to under 20%, … 90 to 100%. In every band with at least 100 different spots, the average chance and the real
   share differ by 10 points at most. A band with fewer than 100 spots is shown, not judged. **If no band has 100 spots, this part is not passed.**

**Fail:** one part fails, the test fails. The table stays. No tuning and no second try on these games.

## Exact gold against bands

The table sees gold in bands of 10, the model sees exact gold and the missing experience. So the model could win on that alone.
The pass mark stays against the table. Beside it we report, not judged, a **small model**: the same regression, groups and settings,
with only level, missing experience and rebuilt gold (the first nine columns above).

- We give the gain of the small model over the table, and of the full model over the small one, each with its 95% range.
- The full model **clearly beats** the small one only if the 95% range of that second gain is above zero.
- If the test passes without that, the report says: the gain comes from finer gold and experience, not from reading the board.
  Health and streak are also only in the full model, so even a clear gain is not proof that the units matter.

## Shown, not judged

- **Reroll games** (level 6 or less when 4-2 begins, or a three-star unit at 4-1): 212 games. They stay in the test and are also reported apart.
- Players at level 8 or more, and at 7 or less.
- The match between chance and real share for each choice alone.
- The table itself, with games and players in every cell.

## Already seen before this page

- The overall shares of the four choices at 4-2: 41% roll (374), 36% both (335), 15% save (137), 8% level (76).
- How many games and players each cell of the table has, and the counts on this page.
- **Not seen:** any score of the table or the model on real games, or how a choice depends on any input. The code was tried on made-up games only.

- For each choice, how much gold came from outside the rules (sales, loot). This was used to check the labels, not to tune anything.

## Check of the fields, before the freeze

A second reader (not the writer of the code) read 200 random rounds from 188 games in the original recordings, with their own code.

- The choice is the same in 200 of 200. Level, experience, gold, bench and items agree in 200 of 200.
- Nothing from 4-2 was found in an input.
- One player already out was counted as "roll". Corrected: that game is left out.

Known small errors we keep:

- **Gold can be 1 too high** after a won 4-1: the gold for winning is sometimes already in the recorded number. This can move a spot by one band. Table and model get the same number.
- **Health is out of date** in 2 of the used games.
- In 3 of the 188 games, experience was bought in the first moments of 4-2. The input keeps the level before it, as it should.
- **"Level" is the least certain label.** Nothing records the purchase itself. In 31 of its 76 spots the experience costs over 5 more gold than
  the player's gold fell, so they sold units, or got gold or experience for free. A one-off gift of 4 experience would look like a purchase.
- A locked shop gives no free refresh, so one paid roll can be missed. At most 3 of the 188 games show signs of it.
