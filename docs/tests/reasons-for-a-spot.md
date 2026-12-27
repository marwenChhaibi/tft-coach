# Test page: what goes together with a good or bad spot?

**STOPPED before the full proof, 27 December 2026, confirmed by NOUR. Only 2 of the 14 questions can find a link of one place, and none finds half a place. See "Why it stops here". Nothing real was run.**

**DRAFT by SAMI, 27 December 2026. NOUR approved the design on 27 December, for code on made-up places only. The sides are counted and a small check on made-up places is done. No final code, nothing real run.** The real run needs a freeze by KARIM and a separate written OK from NOUR.

**Question, at 4-5 and 5-1 only:** when the model of `value-of-a-spot.md` expects a better or worse place than usual, which facts of the spot go together with that?

**These are associations, never "do X and you gain Y places".** Good players have stronger boards and also finish higher. The recordings can't separate the two.

## What was already seen

- `value-of-a-spot.md` ran once on 27 December. 4-5 and 5-1 were trial passes. The other four rounds failed, so they get no reasons and are not in this page.
- **That result also showed how much each group of facts gains when it alone is added to health and level. SAMI has seen those numbers.** They are close to what part 1 below asks, so part of the answer is already known.
- **They were not used to choose the questions.** The list below is every fact group of the frozen page, plus its two baseline facts, health and level. No group was dropped, added or split because of its number.
- The same 993 games and 48 players were used before. **Every pass is a trial**, and a weaker one than usual, for the reason above.

## The seven reasons

| Reason | What is taken out of the model together | Weak side: the bot's words | Strong side: the bot's words | Dividing measure |
|---|---|---|---|---|
| Health | health, health squared, health rank | "less health than usual at this round" | "more health than usual at this round" | health |
| Level | level | "a lower level than usual at this round" | "a higher level than usual at this round" | level |
| Gold and experience | missing experience, gold, gold above 50 | "less gold than usual at the start of this round" | "more gold than usual at the start of this round" | gold, after income and before spending |
| Streak | wins in a row, losses in a row | "lost the last two fights or more" | "won the last two fights or more" | two or more in a row |
| Board and stars | board value, units over level, two-stars, three-stars | "units on the board worth less gold than usual at this round" | "units on the board worth more gold than usual at this round" | board value |
| Items | finished items, loose components | "fewer finished items on the board than usual at this round" | "more finished items on the board than usual at this round" | finished items on the board |
| Pairs | pairs | "no pair waiting for a third copy" | "two or more pairs waiting for a third copy" | pairs: none, or two and more |

- **The words are MALEK's** (27 December). "Weak side" and "strong side" are only for this page; the bot never shows them.
- The bot explains once: "Usual = challengers at the same round." And for the board: "This counts cost and copies, not how well the units fit or fight."

- **Lines between the sides:** for health, gold, board value and finished items, the lower and the upper third of the training players' spots at that round. For level, below or above their commonest level.
  Spots in the middle have neither side.
- **The direction is fixed now:** the weak side should finish lower. If the games say the opposite, the reason fails. The words are not turned round afterwards.
- No unit, trait or comp is named.

Seven reasons at two rounds: **14 questions**. Level is dropped at both rounds after the small check below, so 12 are asked.

## Pass mark, for each reason and round

All five parts:

1. **It adds something.** The model is learned again without the reason's facts. On unseen players its error must be higher, with the range above zero.
   Same model, error, weights, player groups and settings to pick from as in `value-of-a-spot.md`.
2. **It is visible in the real places.** Spots on the weak side are matched with spots of other players on the strong side. The weak side must really finish lower, with the range above zero.
   Each weak spot counts once, whatever its number of matches. Rare places count more, as on the earlier page.
3. **Enough games:** 30 games from 10 players on each side after matching. Otherwise "can't say yet".
4. **The model agrees:** in those matched spots it also expects the weak side to finish lower.
5. Parts 1 and 2 keep their direction without the five busiest players.

**Ranges are widened for all 14 questions:** 99.6% instead of 95%, in parts 1 and 2. Ten thousand redraws of whole players, seed 42.

**Matching in part 2**

| Reason | Held equal |
|---|---|
| Gold and experience, streak, board and stars, items, pairs | same level, health within 10 |
| Level | health within 10 |
| Health | same level, board value within 10 gold |

**The rival is "always say health".** Five of the six reasons still asked are compared at similar health, and part 1 keeps health in the model. So they pass only if they add something health does not already say.

## What the bot may say

For one finished game, at most two reasons:

- Only reasons that passed at that round, and only if this spot is on the weak or strong side of that reason.
- A reason's pull is how far the expected place moves when its facts are set to the round's average. The bot names the largest pulls first.
- A pull under a quarter of a place is not named. Neither is one that points against the words, such as a cheap board that raises the expectation.
- **The fact named must carry the pull.** Three groups hold facts their words do not mention: missing experience, loose components, and two-stars with units over level. So a reason is named only if setting the dividing measure alone to the round's average gives at least half of the group's pull, in the same direction. For gold, "gold above 50" moves with it.
  Otherwise the bot names nothing for that group. *(MALEK's point; the half is SAMI's proposal, KARIM settles it.)*
- **The wording is always:**

> "Challengers in similar spots usually (about 8 in 10) finished in places A to B.
> What stood out at this round: units on the board worth less gold than usual.
> Trial result. This describes what is usual. It does not say why this game ended as it did, or what you should have done."

- "About 8 in 10" is the 80% range of `value-of-a-spot.md`. Two reasons are joined with "and".
- The game's real final place is never in the same sentence as the reasons, nor next to them.

| Outcome | What the bot says |
|---|---|
| No passed reason fits this spot | "No single fact stands out that we can show" |
| Only health passed at the round | "Only health stands out. We can't show anything else" |
| The reason has too few games | nothing about it; the report says "can't say yet" |
| The reason failed | It is never named. The report says "we can't show it", never "it does not matter" |

Never "because", "so" or "due to", never "you should have done X", never a number of places gained.

**What stops it:** if nothing but health passes at both rounds, C2 stops. No tuning and no second try on these games.

## Proof on made-up places first

Before any freeze, the real places are replaced by made-up ones. The spots stay real, so the player and spot counts are as hard as in the real test.

- **Nothing to find beyond health and level:** another reason may be named in at most 1 of 20 sets.
- **Only health drives the place:** board and streak may be named in at most 1 of 20 sets (level too, if it is ever asked again). They go together with health, so this is the likeliest false reason.
- **One planted reason:** it must be named, and no other one, in at least 8 of 10 sets.
- The page must then also say how small a link it can still find, for each reason and round.
- If either mark is missed, the page goes back to NOUR and nothing real is run.

## Small check of what it can find, 27 December

Asked by NOUR before the full proof. **Provisional:** it uses the dividing lines above, which KARIM has not settled, and a scratch script, not the final code.
The spots are real. The places are made up from health, level, a made-up skill per player and one planted reason. Of the real places, only how often each one occurs at the round was used.
10 sets per size. "Found" means parts 1 to 5 all pass. The size is how much lower the weak side finishes than its matches, in places.

| Reason | Games weak / strong, 4-5 | Smallest link found in 8 of 10 sets, 4-5 | Games weak / strong, 5-1 | Smallest link found, 5-1 |
|---|---|---|---|---|
| Health | 328 / 334 | 1.5 places | 316 / 325 | 1.5 places |
| Level | 279 / **8** | **can't say yet:** too few games above the usual level | 296 / 72 | **not found**, even at 3 places (7 of 10) |
| Gold and experience | 327 / 319 | 2 places | 321 / 319 | 1.5 places |
| Streak | 237 / 337 | 1.5 places | 253 / 325 | 1.5 places |
| Board and stars | 335 / 329 | 1.5 places | 320 / 308 | 1.5 places |
| Items | 389 / 413 | 1 place | 398 / 482 | 1 place |
| Pairs | 198 / 466 | 1.5 places | 217 / 406 | 1.5 places |

Sizes tried: a quarter, a half, three quarters, 1, 1.5, 2 and 3 places. Games are those left after matching; except for level, each side has at least 43 players.

- **Level is dropped at both rounds, as NOUR asked for questions it cannot find: "too few players to tell", never "it does not matter".** 12 questions are left. Level stays in the model as part of the spot. The ranges stay widened for 14.
- **The other links must be big:** 1 to 2 places between the two sides. Half a place was found in at most 1 of 10 sets. Many real links may be smaller, so "we can't show it" will be a common answer.
- Part 1 decides: part 2 alone saw nearly every link of 1 place. Neither part is loosened for that.
- The first run planted level at 5-1 wrongly, by a fault in the script. Those 70 sets were made again after the repair; the other sets were planted at the size asked.
- This check does not test false reasons. The full proof above does.

## Why it stops here

NOUR's rule of 27 December, given after this check was made: if fewer than 4 of the 14 questions can be found at a size that would matter in play, no full proof is built.

| Link between the two sides | Questions found in at least 8 of 10 sets |
|---|---|
| Half a place or less | 0 of 14 |
| Three quarters of a place | 0 of 14 |
| **1 place** | **2 of 14** (items at 4-5 and 5-1) |
| 1.5 places | 11 of 14 |
| 2 places | 12 of 14 |

- **The rule gave no size.** The line used here is one place, which is generous: the gaps measured earlier between choices or habits were mostly 0.15 to 0.5 places.
- **That line was picked after the made-up results in this table were known.** The answer is the same at every size up to one place, and turns only between 1 and 1.5.
- **What speaks against stopping:** the two sides here are the lower and upper third, far apart, so a link can be larger than that of one habit. That is most likely for health. But "always say health" is the rival C2 had to beat, so health alone would stop it anyway.

## Limits, written down now

- **Reasons overlap.** A high level often comes with a costly board, and a winning streak with high health. When one is taken out, another can speak for it. So part 1 can miss a reason that matters.
- **Matching holds only level and health equal,** not the other reasons. Part 1 has to do the rest.
- 5-1 only just had enough games for its rarest place: 51, where 50 were needed.
- 4-5 only just passed the earlier page.
- Not in it: augments, positions, which units fit together, the opponents' boards.
- It describes challengers who record their games, and mostly their good games. It is not a new patch.

## To decide before the code

1. **NOUR:** approved for code on made-up places (27 December), after the page `what-changes-the-choice.md` is finished.
2. **KARIM:** the list of reasons, the thirds, the matching limits, the quarter of a place, and the half in "the fact named must carry the pull". These are proposals.
3. **MALEK:** answered on 27 December. The words above are MALEK's, with one condition: the fact named must carry the pull. **KARIM** settles how much.
4. How many spots each side has. Facts only, no places. **Counted on 27 December**, see the small check: only level at 4-5 has too few. A question that cannot reach 30 games from 10 players on each side is marked "can't say yet" before the freeze. **The ranges stay widened for all 14 questions**, also if fewer are left.
