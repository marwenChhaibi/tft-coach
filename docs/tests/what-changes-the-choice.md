# Test page: which fact changes the choice?

**By SAMI, 27 December 2026. Approved by NOUR on 27 December and built. The proof on made-up choices missed one of its two marks, so this page is stopped. Not frozen and not run.** No real choice was compared with any fact for this page. Only the facts were counted.

**Question, for each round and each fact alone:** take two spots with the same level, nearly the same experience and nearly the same gold.
If one fact differs, do challengers choose differently, and by how much?

It is about what players usually do. It never says which choice is better, and no final place is read.
A fact goes together with a choice; it does not prove the reason. Something we can't see, such as an augment, may be behind both.

## The six facts

The same six as in kind 2 of the exam, so this step prepares the bot for it.

| Fact | Side A | Side B | Already in the choice model of 26 December? |
|---|---|---|---|
| Health | 20 or more lower than the other spot | the other spot | yes |
| Streak | two or more losses in a row | two or more wins in a row | yes |
| Two-star units | two or more extra | the other spot | yes |
| Pairs | two or more | none | yes |
| Loose components | two or more | none | **no** |
| Leaning on one cheap unit (a reroll game) | five or more copies of one unit that costs 1 to 3, board and bench together | fewer | **no** |

- **Dropped from our first plan: "gold needed for the next level".** The exam holds experience equal inside a pair, so it cannot be the fact that differs. It stays in the model as part of the spot.
- **The dividing lines are settled.** KARIM's exam uses the same ones (agreed 27 December, before any choice was read).
- A two-star counts as three copies, a three-star as nine.
- Everything is read from the end of the round before, as in the earlier choice tests. The field check for `value-of-a-spot.md` counts here too.
  - All six facts stay. **Health and gold failed there and were repaired:** health is now the one the round starts with, the gold for a win is no longer added twice, and streak gold after monsters is no longer left out.
  - The earlier choice tests still have the gold faults: 1 too much after most won fights, and 1 to 3 too little after monsters. So their numbers and this page's are close but not the same.
  - Loose components are those on the item bench. Components already on a unit do not count.

## Rounds and games

- Rounds 3-2, 3-5, 4-2, 4-5 and 5-1. **Not 4-1:** the choice model failed there, so it can't explain the choice.
- The same fixed list of 993 open challenger games, 48 players. These games were used many times, so **every pass is a trial**.
- Choices are the same four: level, roll, both, save.

How many spots are on each side. These are facts only, counted before the choice is read, so spots with an unsure choice are still in.

| | 3-2 | 3-5 | 4-2 | 4-5 | 5-1 |
|---|---|---|---|---|---|
| Spots with known facts | 977 | 980 | 978 | 968 | 941 |
| Health, lower third at or under / upper third from | 77 / 91 | 67 / 83 | 51 / 70 | 40 / 59 | 31 / 48 |
| Losing two or more / winning two or more | 300 / 353 | 274 / 353 | 240 / 311 | 240 / 359 | 255 / 339 |
| Pairs: two or more / none | 380 / 229 | 407 / 217 | 433 / 220 | 469 / 199 | 415 / 221 |
| Loose components: two or more / none | 294 / 355 | 155 / 521 | 350 / 304 | 155 / 462 | 866 / 13 |
| One cheap unit: yes / no | 99 / 878 | 171 / 809 | 300 / 678 | 331 / 637 | 330 / 611 |

**Loose components at 5-1 can't be judged:** only 13 spots have none, because the monsters of 4-7 just dropped loot. That one gets "can't say yet".
So there are at most **29 questions**, not 30.

## The model and what it must beat

- **Small model:** level, missing experience and exact gold only. It is the small model of the earlier tests and the rival in the exam, with one repair: gold (see below).
- **Full model:** the small model plus the six facts. Same kind of model, same settings to pick from, same seed and same player groups as before.
  It is a separate model from the one frozen on 26 December, because two facts are new. The frozen one is not touched.
- **Model without one fact:** the full model, trained again without that fact.

Every prediction is for players the model never saw.

## What comes out: one card per fact and round

> "4-5, same level and gold: with 20 less health, rolling goes from about X in 100 to about Y in 100. N games, P players."

The card is written by the full model for players it never trained on. It is the model's average over the matched spots of side A, once as they are and once with only that fact changed to what it is, on average, in their matched spots of side B.
So "20 less health" stands for the average gap between the two sides, which is 20 or more. The choice named on the card is the one that changes most. The card is then compared with the real choices.

**How the real change is measured.** Each spot on side A is matched with spots of other players on side B: same level, missing experience within 4, gold within 5.
Each spot on side A counts once, whatever its number of matches. The other facts are not held equal here; the full model does that. So both numbers are needed.

## Pass mark, for each fact and round

**"This fact matters"** needs all four:

1. The model without the fact is worse on unseen players. Its range must lie above zero after allowing for all 29 questions: 99.8% instead of 95%.
   Ten thousand redraws of whole players.
2. In the matched spots the real change goes the same direction as the card, and its 95% range leaves out zero.
3. At least 30 games from 10 players on each side after matching.
4. Parts 1 and 2 keep their sign without the five busiest players.

**"This fact changes the answer"** needs one more: the commonest real choice in the matched spots differs between the two sides.

| Outcome | What the bot may say |
|---|---|
| All five hold | "With this much gold challengers mostly rolled. With 20 less health they mostly did Y" |
| Only the first four hold | "It matters, but does not change the usual choice" |
| Part 3 fails | "Can't say yet" |
| Anything else | "We can't show that it matters". Never "it does not matter" |

**Size of the cards, judged together** over all cards with enough spots: their error must be at least 10% lower than both simple rivals,
"no fact changes anything" and "each fact has the same effect in every round". This copies the exam's mark 2c.

**What stops it:** if no fact changes the answer at 4-2 and none at 4-5, we stop and report. No tuning and no second try on these games.

## What we expect, written down now

- On 26 December the four older facts together made the choice model better by 1.4% at 3-2 (not clear), 5.0% at 3-5, 4.6% at 4-2, 8.2% at 4-5 and 7.6% at 5-1.
  That is all of them together. **One fact alone will add less, so many of the 29 will probably fail.**
- 3-2 is the weakest round. We keep it because the exam asks about it.
- Health and streak go together, and so do two-stars and one cheap unit. Taking one out lets the other speak for it. So part 1 can miss a fact that does matter.
- 48 players are few for a 99.8% range. We keep the strict mark and accept missing small effects.

## Proof on made-up games first

Before the freeze, choices are replaced by known secret rules, such as "under 40 health they roll".

- The method must name the right fact in at least 8 of 10 sets, the same mark as the exam.
- With choices that follow only level and gold, it may name a fact in at most 1 of 20 sets.
- If it misses either, the page goes back to NOUR and nothing real is run.

## Result of the proof on made-up choices, 27 December 2026

**One of the two marks was missed, so this page stops here and goes back to NOUR. Nothing real was run.**
The sets were scored once, with marks written in the code before the first score.

**What was made up:** only the choices. The spots, their facts, the 48 players and the number of spots per round are those of the real test: 894 at 3-2, 910 at 3-5, 913 at 4-2 (47 players), 925 at 4-5 and 938 at 5-1.
How common each choice is in a round comes from results already published. No real choice was set next to a fact.

| Mark | Needed | Result |
|---|---|---|
| Nothing to find: a fact is named anyway | at most 1 of 20 sets | **0 of 300: passed.** 100 sets with level and gold only, 100 with players' own habits added, 100 with habits and sudden steps in gold |
| One planted fact that moves rolling by 30 points out of 100, or as far as it can: it is named in most rounds, and no other fact is named | at least 8 of 10 sets | **33 of 60: missed** |

| Planted fact | Right sets |
|---|---|
| Health | 10 of 10 |
| Two-star units | 10 of 10 |
| Pairs | 9 of 10 |
| Streak | 2 of 10 |
| Loose components | 1 of 10 |
| One cheap unit | 1 of 10 |

**In all 27 misses the fact was not named often enough. A wrong fact was never named.** So the method is safe but too blind for three of the six facts.

### The smallest change it can find

20 sets for each size: 5, 10, 15, 20, 30 and 40 points. The table gives the smallest size tested that was found in at least 16 of 20 sets, as points out of 100 in how often players roll.

| Fact | 3-2 | 3-5 | 4-2 | 4-5 | 5-1 |
|---|---|---|---|---|---|
| Health | 16 | 20 | 30 | 30 | 30 |
| Two-star units | 10 | 15 | 20 | 30 | 20 |
| Pairs | 19 | 30 | 40 | not even 40 | not even 40 |
| Streak | not even 23 | 40 | not even 40 | 40 | 40 |
| Loose components | 24 | not even 40 | 40 | 40 | too few spots |
| One cheap unit | 40 | 40 | 40 | not even 40 | not even 40 |

- At 3-2 and 3-5 some facts can't move the choice by 30 or 40 points at all. There the table shows how far they really moved it.
- **What blocks it is part 1 of the pass mark:** "worse without the fact", with a 99.8% range over 48 players. Part 2, the real change in the matched spots, usually saw changes from 15 to 20 points.
- A change under 10 points is practically never found, for any fact.

## Where it stands

1. NOUR approved this page for made-up choices on 27 December.
2. KARIM and SAMI use the same dividing lines.
3. The code is written, with 20 tests. The full suite is green.
4. The proof missed a mark. **NOUR decides what happens next.** Until then: no freeze, no check of the two new facts, no real run.

**SAMI's proposal, not decided:** ask only about health, two-star units and pairs. Streak, loose components and one cheap unit get "can't say yet".
That is 15 questions instead of 29. It needs a changed page and a new proof on new made-up sets, with the same two marks. The choice of these three rests only on made-up choices.
