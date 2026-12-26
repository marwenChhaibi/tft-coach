# Test page: a shop offers a unit. Does a challenger buy it?

Written before any score was computed. Code: `lab/tftlab/offers.py`. It becomes final when a second person freezes it by commit.
After that, the page, the code and the list of games cannot change. **The run needs its own written OK, given after the counts below were read.** It runs once.

**Question:** for each unit offered in a shop, does a small model say the chance of buying it better than how often challengers bought at the same stage, unit cost and copies held?
It is about what players usually do. It cannot say what is better, and no final place is read. **Selling is not part of this test.**

## Games and offers

- The same list of 993 open challenger games of patch period 19.2b that ended before 26 December 2026, 00:00 UTC. Its sha256 is
  `fac7fdeee11688caa782a1b2d3c8a5b852576df42dd446a7ab962181fb5172ab`.
- The shops are only in the original recordings. 69 of the 993 games have none and are left out.
- These games were used before, for the tests of the choice and of the number of rolls. So a pass is a **trial pass** until it holds on newer games.
- **One row is one offered unit.** Stage 1 is left out. The fourth round of a stage is not in the recordings.
- sha256 of all offers used (inputs, bought or not, player, game): `7f0b609a93d490bd40e2428470ae0a82545e25d76fad95fb12fcd5c18b907589`.
  The freeze and the run compute it again and refuse if it differs, before any score.

| Rounds from 2-1 on, in the 924 games with an original | |
|---|---|
| **Used** | **20,961** |
| Round before not fully recorded (867 of them are 2-1) | 897 |
| No shop recorded | 342 |
| A shop without five units of known price | 176 |
| Already out | 147 |
| Round before missing | 7 |

A round is left out whole, so no shop of a used round is missing from the count of gold and copies.

## Counts

**313,655 offers in 62,731 shops, 54,198 bought (17%).** 921 games, **48 players**. One player has between 240 and 17,285 offers. The five busiest have 69,400 (22%).

| Group | Offers | Bought | Part bought |
|---|---|---|---|
| Stage 2 | 24,855 | 9,118 | 37% |
| Stage 3 | 47,950 | 12,078 | 25% |
| Stage 4 | 120,840 | 18,457 | 15% |
| Stage 5 | 81,595 | 9,998 | 12% |
| Stage 6 and later | 38,415 | 4,547 | 12% |
| Cost 1 | 65,488 | 10,153 | 16% |
| Cost 2 | 81,973 | 12,527 | 15% |
| Cost 3 | 91,851 | 13,659 | 15% |
| Cost 4 | 60,428 | 12,672 | 21% |
| Cost 5 | 13,915 | 5,187 | 37% |
| No copy held | 269,226 | 28,358 | 11% |
| One copy held | 17,900 | 10,277 | 57% |
| Two copies held | 7,632 | 6,368 | 83% |
| Three copies or more | 18,897 | 9,195 | 49% |
| First shop of the round | 104,805 | 26,502 | 25% |
| After a roll | 208,850 | 27,696 | 13% |

**Rows are not proofs.** Offers of the same shop hang together (one purse, one bench), and so do the shops of a game and the games of a player.
So 313,655 rows weigh like 48 players, not like 313,655 answers. Every range redraws **whole players**, and no player is on both sides.
Two thirds of the rows come after a roll, so games with long roll-downs weigh most. The result with every game weighing the same is shown next to the judged one.

## What is known at the moment of an offer

The recording keeps the shops of a round **in the order they opened**, and marks what was bought in each. It keeps no order inside one shop and no time for anything else.
So the inputs are fixed **when the shop opens**, the same moment for its five units.

| Known | Input |
|---|---|
| The offer | stage, round, unit cost, how many of the same unit are in this shop |
| The end of the round before | level and missing experience (with the free experience), health, streak, two-stars, pairs, units on the bench; if this unit is on the board; items on it; how many board units have a trait of this unit; the largest count of such a trait |
| Shops opened earlier in this round | shop number (each one after the first is a roll); copies held = end of the round before + bought in earlier shops |
| Worked out | gold at the start (round before + income); gold now = that − 2 for each roll so far − the price of units bought in earlier shops; if that pays for the unit |

| Not known, so not an input | What it does to the result |
|---|---|
| **Other units bought in the same shop**, and in what order | Never used, in either direction. Someone who can pay for one of two units shows up as one buy and one pass |
| **Units sold in this round** | Gold and copies can be wrong after the first shop. Sales are in no record |
| **When experience was bought** | Our level is the one at the start of the round. The level was higher at the end in 3,823 of the 21,283 rounds where it is known (18%), and in 1,402 of 6,821 rounds with a roll (21%) |
| Gold from loot, the carousel or augments | Gold now can be too low. 5,968 of the 54,198 buys (11%) are above our count of gold |
| Augments, and items lying loose | They change what fits a player. Not used |
| A locked shop | The recording never shows the same shop again in the next round, so a lock cannot be seen |
| Units on the bench at the moment of the offer | Only the bench at the end of the round before is known |

Never an input: this shop's own buys, anything of a later shop, the end of this round, the unit's name, the player's name, the final place.
Tests change each of these and fail if one input moves. The traits of a unit are read from the shops of all games: that is a fact of the game, not of a player.

## The two predictors

**The table (baseline).** The part bought among the training players for the same stage (2 to 6, later stages with 6), cost (1 to 5) and copies held (0 to 9, more with 9).
A thin cell is pulled towards the same cost and copies at any stage, and that towards all offers. How strongly: 4, 30 or 200 offers.

The roadmap calls this "the commonest choice". Measured by its chance, the table is a harder opponent than a plain yes or no.

**The model.** Small decision trees added one after the other (scikit-learn 1.5.2, `HistGradientBoostingClassifier`): step .08, at most 16 leaves, at least 200 offers in a leaf,
penalty 1, no early stopping, seed 42. The number of trees is 60, 150 or 400. Its 20 columns are listed in `COLUMNS` in the code.

## How it runs

- Seed 42; five player groups, made as in the 4-2 test, dealt by number of offers. Each group is predicted by a table and a model that saw none of its players.
- Each predictor's one setting is chosen inside the training players only, by four player groups, taking the smallest error.
- **Error:** the log loss, averaged over offers. Gain = 1 − the model's error / the table's error.
- **95% range:** ten thousand redraws of whole players, of the predictions already made. The models are not trained again in each redraw.
- **Without the five busiest players:** they are removed, and everything is trained and predicted again.
- A second run is refused, also after a failure in the middle.

## Pass mark: all five parts

One answer, over all offers together:

1. The error is at least **5% lower** than the table's.
2. The 95% range of the gain is above zero.
3. Its likelier answer (buy or pass, split at 50%) is right at least as often as the table's.
4. Without the five busiest players, the gain is still above zero.
5. **The chances hold:** the offers are split into ten bands by the chance of buying the model gave. In every band of 100 offers or more, the real part bought is within
   10 points of the average chance said.

**Fail:** one part fails, and the table stays. No tuning and no second try on these games.

## How it is reported

- The one answer, with each of the five parts. Next to "right as often" stands how often "never buy" is right (83% of offers are passes), because that number looks high by itself.
- Shown, not judged, and never used to claim a pass for a part: each group of the table above with its gain and bands; offers above our count of gold; every game weighing the same;
  how many players have a gain; and the small model (stage, cost, copies, level, gold now), to see if a gain is only gold and level.
- If a stage or a cost has bands that are far off, we say so next to a pass, and that group is not used for Marwen.
- A sentence for Marwen, if used, is "most challengers bought here", marked as usual, not better, and only after the game.
- The chances are for one offer alone. They cannot be multiplied to get the chance of a whole shop.

## Already seen before this page

- The results of the tests of the choice at six rounds, from the same games. The number-of-rolls test had not been run when this page was written.
- The counts on this page. They include the part bought per stage, cost and copies held, so we know how the table's three numbers look one at a time.
- **Not seen:** any error of the table or the model on real answers, or how buying depends on any other input.
- To measure time and memory, the code ran once on the real inputs with **made-up answers** (a coin with 17%): 190 seconds, 706 MB, no gain found. That says nothing about real buying.

## Check of the fields, before the freeze

By the writer of the code, on the 22,187 rounds from 2-1 on with a shop recorded, before leaving rounds out:

- **Shops against the counter of rolls**, which is recorded apart: shops minus the free one is equal to it in 22,097 rounds (99.6%), lower in 49 and higher in 41.
- **Units held.** In the 21,267 rounds with both ends known, copies at the end are exactly the round before plus the buys in 5,430 (26%). Copies are gone in 13,450 (63%): sold, or lost for another reason.
  Copies appeared without a buy in 5,337 (25%): loot, the carousel, augments. So **copies held can be too high or too low**: in the first shop when loot came in just before, in later shops also after sales.
- **Bought is not kept:** 16,862 of 55,627 bought copies (30%) are not held when the round ends. The question here is only if the unit was bought.
- **Gold at the start:** in 2,252 quiet rounds (no buy, roll, experience or lost unit) our count is within 1 gold of the end in 44% and within 5 in 1,651 (73%).

Table and model get the same copies, right or wrong.

**Why selling is left out:** its mark asks for the missing units to be explained in at least 95% of the rounds. No record says what was sold, so that needs its own page.
