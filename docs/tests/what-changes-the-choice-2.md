# Test page: which fact changes the choice? Second and last version

**FROZEN on 27 December 2026 by a second person (KARIM), by the last commit that changed this page. Not run.** From here on nothing changes, and all 13 questions run once, together.

**By SAMI, 27 December 2026. Approved by NOUR on 27 December for one last proof on made-up choices. That proof passed every naming mark the same day; the size of the cards is shown, not judged.** No real choice was compared with any fact for this page. Only the facts were counted.

**Why a second version:** the first one, `what-changes-the-choice.md`, asked 29 questions and missed a mark on made-up choices. It never named a wrong fact, but found the planted one in only 33 of 60 sets. That page stays as it is.

**What changed:** 13 questions instead of 29, a range widened for 13, and one more kind of made-up set. No mark is looser. The 13 were chosen from made-up choices only.

**This is the last version on these 993 games.** If it misses a mark, C3 closes as "can't say with 48 players" and waits for more players.

**Question, for each round and each fact alone:** take two spots with the same level, nearly the same experience and nearly the same gold.
If one fact differs, do challengers choose differently, and by how much?

It is about what players usually do. It never says which choice is better, and no final place is read.
A fact goes together with a choice; it does not prove the reason. Something we can't see, such as an augment, may be behind both.

## The 13 questions

| Fact | 3-2 | 3-5 | 4-2 | 4-5 | 5-1 |
|---|---|---|---|---|---|
| Health | asked | asked | asked | asked | asked |
| Two-star units | asked | asked | asked | asked | asked |
| Pairs | asked | asked | asked | can't say yet | can't say yet |
| Streak, loose components, one cheap unit | can't say yet | can't say yet | can't say yet | can't say yet | can't say yet |

- Where we can't say yet, the card says **"too few players to tell"**. It never says "it does not matter".
- **The facts we don't ask about stay in the model** as part of the spot. So health should not quietly speak for streak.
- **Health and streak can still be mixed up.** They go together, and 48 players are few to tell them apart. A pass for health does not prove that streak plays no part.

## The six facts

The same six as in kind 2 of the exam.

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

## The model and what it must beat

- **Small model:** level, missing experience and exact gold only. It is the small model of the earlier tests and the rival in the exam, with one repair: gold (see below).
- **Full model:** the small model plus the six facts. Same kind of model, same settings to pick from, same seed and same player groups as before.
  It is a separate model from the one frozen on 26 December, because two facts are new. The frozen one is not touched.
- **Model without one fact:** the full model, trained again without that fact.

Every prediction is for players the model never saw.

## What comes out: one card per fact and round

> "4-5, same level and gold: with 20 less health, rolling goes from about X in 100 to about Y in 100 (95% range of the change: L to H points). N games, P players."

The card is written by the full model for players it never trained on. It is the model's average over the matched spots of side A, once as they are and once with only that fact changed to what it is, on average, in their matched spots of side B.
So "20 less health" stands for the average gap between the two sides, which is 20 or more. The choice named on the card is the one that changes most. The card is then compared with the real choices.

**How the real change is measured.** Each spot on side A is matched with spots of other players on side B: same level, missing experience within 4, gold within 5.
Each spot on side A counts once, whatever its number of matches. The other facts are not held equal here; the full model does that. So both numbers are needed.

## Pass mark, for each fact and round

**"This fact matters"** needs all four:

1. The model without the fact is worse on unseen players. Its range must lie above zero after allowing for all 13 questions: 99.6% instead of 95%.
   It is the same rule as in the first version: 5% shared by all questions.
   Ten thousand redraws of whole players.
2. In the matched spots the real change goes the same direction as the card, and its 95% range leaves out zero.
3. At least 30 games from 10 players on each side after matching.
4. Parts 1 and 2 keep their sign without the five busiest players.

**"This fact changes the answer"** needs one more: the commonest real choice in the matched spots differs between the two sides.

| Outcome | What the bot may say |
|---|---|
| All five hold, and it is no close call | "With this much gold challengers mostly rolled (A in 100, against B for Y). With 20 less health they mostly did Y (C in 100, against D for rolling)" |
| All five or only the first four hold, and it is a close call | "It matters. Which choice is the usual one is a close call", with the same four shares. Never "mostly" |
| Only the first four hold, and it is no close call | "It matters, but does not change the usual choice", with the same four shares |
| Part 3 fails, or the question is not asked | "Can't say yet: too few players to tell" |
| Anything else | "We can't show that it matters". Never "it does not matter" |

**Close calls** (added by NOUR on 27 December; wording only, no mark changed). "Changes the answer" compares the commonest choices without a range, so two nearly equal ones can swap by chance.

- The text always shows the shares of both choices on both sides.
- If the two commonest choices are within 10 points out of 100 of each other on either side, it says "close call", never "mostly". The bot then makes no flat statement about the usual choice.

**Pairs at 4-2:** a "can't show it" there always carries this note: "Even a change of 30 points was found in only 13 of 20 made-up sets."

**Size of the cards: shown, not judged.** The code still compares the cards' error with two simple rivals, "no fact changes anything" and "each fact has the same effect in every round", and writes `passed` when it is at least 10% lower than both.
**That `passed` is not a pass, and no sentence may rest on it.** KARIM found on 27 December that it also says yes when there is nothing to find:

| Made-up sets | Size "passed" |
|---|---|
| Nothing to find: habits / habits and steps / plain | 70, 67 and 77 of 100 |
| Only an unasked fact: pairs at 4-5 and 5-1 / loose components / one cheap unit / streak | 72, 66, 63 and 35 of 100 |
| One asked fact | 29 of 30 |

This mark was in the page as a judged one until then. It was taken out, with NOUR's agreement, after the made-up sets were scored and before any real choice was compared with a fact. The code did not change.

**So the numbers the bot gives are the real ones:** when a fact is named, it gives the real change in the matched spots with its 95% range, never the card's number as proven. In the example at the top of "What comes out", X and Y are the real shares.
Only clear changes are named, so the ones named will tend to look a little larger than they are.

**Enough spots in the round:** a round needs 500 spots from 30 players, and each of the four choices 30 spots from 10 players. Otherwise all its questions become "can't say yet". Today this stops no round.

**What stops it:** if no fact changes the answer at 4-2 and none at 4-5, we stop and report. No tuning and no second try on these games.

## What we expect, written down now

- On 26 December the four older facts together made the choice model better by 1.4% at 3-2 (not clear), 5.0% at 3-5, 4.6% at 4-2, 8.2% at 4-5 and 7.6% at 5-1. One fact alone will add less.
- 3-2 is the weakest round. We keep it because the exam asks about it.
- 48 players are few. We keep the strict mark and accept missing small effects. In the first proof, a change under 10 points out of 100 was practically never found.

## Proof on made-up choices first

The spots, their facts and the players are those of the real test. Only the choices are made up, with new seeds. The real choice is never read.
Everything below was fixed before the first set was scored. **The sets are scored once.**

| Kind of set | Sets | Mark |
|---|---|---|
| **Nothing to find:** only level and gold move the choice; the same with players' own habits; the same with habits and sudden steps in gold | 100 of each | a fact is named in at most 1 of 20, for each kind alone |
| **One asked fact** moves rolling by 30 points out of 100, or as far as it can: health, two-star units or pairs | 10 of each | it is named in more than half of its rounds, and no other fact is, in at least 8 of 10, **for each fact alone** |
| **Only a fact we don't ask about** moves rolling by 30 points: streak, loose components, one cheap unit, or pairs at 4-5 and 5-1 | 100 of each | a fact we ask about is named in at most 1 of 20, for each of the four alone |
| **Smallest change found:** 5, 10, 15, 20, 30 and 40 points, for each question | 20 of each | no mark; reported for each fact and round |

If any mark is missed, C3 closes. Nothing real is run, and there is no third version.

### Result, 27 December 2026: every naming mark passed

The size of the cards is no longer a mark: see "Size of the cards" above.

1,090 sets, scored once. The code was the same before and after.

| Kind of set | Result | Mark |
|---|---|---|
| Nothing to find, three kinds | 0 of 100 sets named a fact, for each kind | passed |
| One asked fact: health | 10 of 10 right | passed |
| One asked fact: two-star units | 10 of 10 right | passed |
| One asked fact: pairs | 10 of 10 right | passed |
| Only streak, loose components, one cheap unit, or pairs at 4-5 and 5-1 | 0 of 100 sets named another fact, for each of the four | passed |

**Smallest change it finds in at least 16 of 20 sets**, in points out of 100:

| Fact | 3-2 | 3-5 | 4-2 | 4-5 | 5-1 |
|---|---|---|---|---|---|
| Health | 16 | 20 | 20 | 30 | 30 |
| Two-star units | 10 | 15 | 20 | 30 | 20 |
| Pairs | 15 | 30 | **40** | not asked | not asked |

**What this pass does not say:**

- **Pairs at 4-2 is a weak question.** A change of 30 was found in only 13 of 20 sets, and in 6 of the 10 sets of the second mark. Pairs passed that mark because 3-2 and 3-5 were always found, and more than half of the rounds is enough. A "can't show it" there will say very little.
- **Changes of 5 points are practically never found, and changes of 10 only for two-star units at 3-2.** So "can't show that it matters" will often mean "too small for 48 players to show".
- At 3-2 the facts cannot move the choice by 30 points: 16 for health, 12 for two-star units and 18 for pairs were the most.
- The 13 questions were picked from the first proof, on the same spots. The new sets have new seeds, but these are the same players and facts.
- In the made-up sets the effect of a fact is simple and steady. Real habits can be less regular, so the real test may find less.
- Loose components at 5-1 could not be planted: too few spots.
- "Changes the answer" compares the commonest choices without a range. See "Close calls" above.

## Fingerprints

The list of games: `fac7fdeee11688caa782a1b2d3c8a5b852576df42dd446a7ab962181fb5172ab`

| Round | Spots used | Players | Fingerprint of the spots |
|---|---|---|---|
| 3-2 | 894 | 48 | `59baf86bd94e8489579afb00345ec4e215bbc3a6a912bdc0085936da32545273` |
| 3-5 | 910 | 48 | `33afc2947278f4ec23aa975957216e16a8bc0528a0dc613d43b63eb79ecf26be` |
| 4-2 | 913 | 47 | `9d6fad69fac3b7b2b0fe7ae474091b9822ec5a5a8db8fbd80f1e4ddf175a3044` |
| 4-5 | 925 | 48 | `c3a21a81671a72abbd36c17eef9b07baca6c776e41b9372970785a51eb0b8673` |
| 5-1 | 938 | 48 | `020a8330f6dc3764c26f660a5c7812978af70dbc494d431a002787634af3d202` |

Matched games on side A / side B, counted from the facts alone:

| Fact | 3-2 | 3-5 | 4-2 | 4-5 | 5-1 |
|---|---|---|---|---|---|
| Health | 374 / 548 | 554 / 697 | 672 / 692 | 745 / 712 | 720 / 642 |
| Two-star units | 510 / 741 | 618 / 764 | 652 / 709 | 733 / 734 | 702 / 712 |
| Pairs | 324 / 205 | 347 / 194 | 367 / 198 | not asked | not asked |

Frozen with this page: `matters.py`, `value.py`, `choice.py`, `choices.py`, `holders.py`, `fights.py`, `season.py`, `shop.py`, `costs.py`, `patches.py`, `lock.py` in `lab/tftlab/`, and `tftcoach/metatft.py`.
The proof's code is not part of the real run: `matters_proof.py`, sha256 `a236e461d0cfb6924220638da849df3885fcbfd527c56c115c8b370802324561`. `matters.py` is still the file of the proof, sha256 `58e599d0a0cf36466e5d569303da00aea5fae57f85dd2dd1af9c743bc364e577`.

## The second person's check, before the freeze

- All five fingerprints and every count in the tables were computed again and match.
- **The two facts that are new to the model**, loose components and five copies of one cheap unit, were read again from the raw recordings by a second reader: 0 differences in just over 4,500 spots. It uses the same price table and unit names.
- **69 of the 993 games have no raw recording, so these two facts are unchecked there.**
- "No loose component" can still mean one that is already on a unit. That is so for 111 to 286 spots in each round from 3-2 to 4-5.
- Changing the asked round itself (all but the health it starts with), every later round and the final place moved 0 of 4,844 spots.
- The proof's saved sets were scored again and give the figures above. The sets themselves were not run again.
- The size mark was judged until this check. It also passed when there was nothing to find, so it is shown only.
- Found weak, and accepted as written: pairs at 4-2, and the 13 questions chosen on the same players.
- Not solved, only known: two of the players can have been in the same lobby, so their spots are not fully apart. The redraws are by player.

No real choice was compared with any fact for any of this.

## Left to do

1. `freeze` with the id of this commit.
2. NOUR's separate written OK for the single run.
