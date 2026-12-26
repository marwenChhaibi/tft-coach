# Test page: a new finished item is on the board. Which unit wears it?

Written before any score was computed. Code: `lab/tftlab/holders.py`. It becomes final when a second person freezes it by commit.
After that, the page, the code and the list of games cannot change. **The run needs its own written OK, given after the counts below were read.** It runs once.

**Question:** a finished item is seen for the first time in a game. Does a small model name the unit that wears it better than the simple rule "the unit on this board that most often holds this item"?
It is about what challengers usually do. It cannot say what is better, and no final place is read.

## "Build now or wait" is left out

The plan asked two questions. This one cannot be answered honestly from the recordings, so there is no test of it, and no number about waiting may be quoted from here.

The recordings show the board, and the loose components, once per round. They never show the moment of a build, and the two are not taken at the same moment.
Counted in the 924 games with an original recording:

| What should fit if builds could be dated | What the recordings show |
|---|---|
| A new item appears: both its components leave the loose list in that round | **1,949 of 10,780 (18%)** |
| … or left it in an earlier round | 1,428 (13%) |
| … only one of the two was ever seen loose | 2,812 (26%) |
| … neither was seen leaving | 4,591 (43%) |
| A component leaves the loose list: a new item shows it that round | 7,003 of 14,110 (50%); the other 7,107 (50%) show nothing |
| Two or more components leave together: an item made of them is there the same round | 1,314 of 3,185 (41%) |
| … it is there one to five rounds later | 965 (30%) |
| … never | 906 (28%) |

So in more than half of the cases a "wait" could be a build seen late, a component put on a unit, or one that came and went inside one round.
Any label "built" or "waited" would be wrong too often to learn from. Better data would be needed: a record of each build with its time.

What the recordings do show is the state at the end of a round. These plain counts are related to the habit "items built by 3-2 and 4-2", but do not measure it:
the habit counts loose components left over, and this counts items worn.

| Worn at the end of | Games | Middle | Middle half | None | 1 | 2 | 3 | 4 or more |
|---|---|---|---|---|---|---|---|---|
| 2-1 | 986 | 0 | 0 to 1 | 586 | 309 | 88 | 3 | 0 |
| 3-2 | 991 | 3 | 2 to 4 | 44 | 65 | 254 | 368 | 260 |
| 4-2 | 991 | 5 | 4 to 6 | 37 | 24 | 34 | 64 | 832 |

Only the 36 items made of two components count here, so games with many emblems or artifacts show fewer.

## Games and spots

- The same list of 993 open challenger games of patch period 19.2b that ended before 26 December 2026, 00:00 UTC. Its sha256 is
  `fac7fdeee11688caa782a1b2d3c8a5b852576df42dd446a7ab962181fb5172ab`.
- These games were used before, for the tests of the choice, of the number of rolls and of the shop. So a pass is a **trial pass** until it holds on newer games.
- **A spot is one item, one of the 36 made of two components, seen worn for the first time in that game, from 2-1 on.** The answer is the unit that wears it at the end of that round.
- sha256 of all spots (inputs, answer, item, unit, player, game, round), with those of the round-before version below: `83a739d332bedfbbd13e76610411da8d26f5a31b181b1d29e4a39cf7a02f8a5b`.
  The freeze and the run compute it again and refuse if it differs, before any score.

| Items seen for the first time | |
|---|---|
| **Used** | **9,479** |
| Not one of the 36 (emblems, artifacts, radiant items): not built from two ordinary components, or tied to one unit | 1,288 |
| A second copy of an item already seen: which copy is the new one is not known | 1,111 |
| Two copies at once | 142 |
| A unit of unknown price on the board (names of the set before) | 99 |
| Round before missing | 15 |
| Only one unit on the board | 8 |
| Worn by something nobody buys | 5 |

## Counts

**9,479 spots in 986 games of 48 players**, with 63,802 units to choose from: 7 units on a middle board. Picking blindly is right 16% of the time.
One player has between 6 and 583 spots; the five busiest have 2,094 (22%).

| Group | Spots |
|---|---|
| Stage 2 | 1,534 |
| Stage 3 | 2,250 |
| Stage 4 | 2,891 |
| Stage 5 | 2,179 |
| Stage 6 and later | 625 |
| A unit already wore a component of it | 2,251 |
| No unit wore a component of it | 7,228 |

Each of the 36 items: from 548 (Gargoyle Stoneplate) and 481 (Spear of Shojin) down to 116 (Dragon's Claw), 99 (Bramble Vest) and 73 (Quicksilver).
**An item that the training players had under 30 times gets no answer.** Today none falls under it: all 9,479 spots get one.

**Spots are not independent.** Items of one game follow the same plan. So every range redraws **whole players**, and no player is on both sides.

## What is known, and what is not

One line per unit on the board. **The board is the one at the end of the round, but without its items.** All items are those of the round before.

| Input | From |
|---|---|
| Stage, round; units on the board; stars, cost and number of copies of this unit; the highest cost and stars beside it | which units stand there at the end of this round |
| Was this unit on the board, or on the bench | the round before |
| Finished items and components on it; components of the asked item on it; items on it that need one of the same components; most items on another unit; items on the board | the round before |
| How often this unit holds this item, an item that needs one of the same components, any item; and each of these against the best unit of the board | the training players only |

| Not known, or known and not used | What it does to the result |
|---|---|
| **When the item was built, and the board at that moment** | The board and its stars are those at the end of the round. A unit bought or upgraded after the build looks as if it had been there |
| **If the item was built, moved or given** | "Seen for the first time" also takes in an item that sat on the bench or came finished from loot |
| **Other new items of the same round** | Never used, in either direction. 1,683 rounds have two or more spots, and players place them together |
| Units on the bench can wear items; the recording almost never shows them | Such an item is seen when the unit comes to the board |
| Room on a unit | 884 holders (9%) wore three items or more the round before, so something left them in between. Three items is therefore no reason to rule a unit out |
| Augments, and what the player plans next | They may explain a choice that looks strange here |
| Positions: these are recorded, but not used | They are chosen together with the holder, so they could give it away |

Copies of one unit are taken together: the holder is one of two or more copies in 124 spots, and which copy is not asked.
Tibbers does not come free with Annie: shops offered it 905 times, it was bought 334 times, and it stands on boards without Annie. So it is a unit to choose like any other.
A unit with Thief's Gloves shows two random items each round. Only its gloves are read.

**Does the holder last?** One round later the item is on the same unit in 8,023 of 9,092 spots (88%), on another in 627 (7%), gone in 442 (5%).
387 have no next round. So the answer is mostly a lasting choice, but one in nine is not.

**The place of the item is in no input.** Tests give the new item to each unit of a board in turn, and every input stays the same.
They also change the other items of the round, every later round, all other numbers of the round, the player and the place: no input moves.
And they hide the answers from the finished predictors: no chance moves. A training line takes its "how often" numbers from other players, never from its own.
**One hint remains, and it cannot be removed:** the units and stars are those at the end of the round. A unit bought or upgraded after the build is on the board, and its presence can hint at the holder.
How big the hint can be, counted:

| | Holders | Other units on the board |
|---|---|---|
| Not owned at all the round before | 466 of 9,479 (4.9%) | 3,640 of 54,323 (6.7%) |
| More stars than the round before (units owned then) | 1,045 of 9,011 (11.6%) | 3,259 of 48,405 (6.7%) |

So a unit that is new is not more often the holder, but one that was just upgraded is. The model may use that. A pass therefore says that it reads the board at the end of the round well,
not that it could have said so at the moment of the build.

**The round-before version, shown beside it and never judged.** The same spots, the same table and the same model, with nothing at all of the asked round: the units to choose from are those owned the round before,
on the board or the bench, with the stars and items they had then.

- It has 9,011 spots. In 466 the holder was not owned the round before, and in 2 there was no fair choice. Things on the bench that have no shop price, such as anvils, are no choice.
- It has more units to choose from (the bench too), so its error is not put next to the main one. What is shown: its gain over its own table with a 95% range; how often it is right, and how often the main model and table
  are right on the same spots; and how often it is right over all spots, with the 466 and the 2 counted as wrong.
- If the main test passes and this version is right clearly less often, the report says that part of the pass rests on what happened during the round. The answer of the test does not change.

## The two predictors

**The table (baseline).** For each unit on the board, how often it held this item among the training players; the board's numbers are then made to add up to 100%.
"How often" is either the part of the boards with this unit and a new item of this kind in which it was the holder, or the plain number of times. Both are pulled towards how often the unit holds any item,
with a strength of 1, 5, 25 or 125 boards. The training players choose between these eight. So the table is given its best form.

**The model.** Small decision trees added one after the other (scikit-learn 1.5.2, `HistGradientBoostingClassifier`): step .08, at most 16 leaves, at least 50 lines in a leaf,
penalty 1, no early stopping, seed 42. The number of trees is 60, 150 or 400. It scores each unit, and the scores of a board are made to add up to 100%.
Its 16 columns are listed in `COLUMNS` in the code, plus the six "how often" numbers.

## How it runs

- Seed 42; five player groups, made as in the 4-2 test. Each group is predicted by a table and a model that saw none of its players.
- Each predictor's setting is chosen inside the training players only, by four player groups, taking the smallest error.
- **Error:** the log loss of the unit that really wore the item, averaged over spots. Gain = 1 − the model's error / the table's error.
- **95% range:** ten thousand redraws of whole players, of the predictions already made. The models are not trained again in each redraw.
- **Without the five busiest players:** they are removed, and everything is trained and predicted again.
- A second run is refused, also after a failure in the middle.

## Pass mark: all five parts

One answer, over all spots together:

1. The error is at least **5% lower** than the table's.
2. The 95% range of the gain is above zero.
3. The unit it finds likeliest is the holder at least as often as the table's. A tie counts for its part.
4. Without the five busiest players, the gain is still above zero.
5. **The chances hold:** the units are split into ten bands by the chance the model gave them. In every band of 100 units or more, the real part that were the holder is within
   10 points of the average chance said.

**Fail:** one part fails, and the table stays. No tuning and no second try on these games.

## How it is reported

- The one answer, with each of the five parts. Next to "right as often" stands how often a blind pick is right.
- Shown, not judged, and never used to claim a pass for a part: each stage, each item, and "a unit already wore a component" apart; a small model (stars, cost and the "how often" numbers only);
  how many players have a gain; the form of the table that was chosen; the round-before version.
- Items with few spots have wide ranges. A single item is not called good or bad from this page.
- A sentence for Marwen, if used, is "most challengers had it on this unit at the end of the round", marked as usual, not better, and only after the game.

## Already seen before this page

- The results of the tests of the choice at six rounds, of the number of rolls and of the shop, from the same games. None is about items.
- The counts on this page, and twelve random spots with their answers, which a second person checked: eleven normal or believable, one strange (Evenshroud on a new one-star Vi at 5-5).
  That recording was opened, and it is read correctly: Vi arrives that round and also takes two emblems from another unit. No input was changed because of the answers in them.
- Six sums about the holders: 8,751 stood on the board the round before, 262 only on the bench, 466 were new, 1,045 had just gained a star, 1,755 already wore a component of the item,
  and Tibbers was the holder in 22 of its 411 boards.
- **Not seen:** any error of the table or the model on real answers, how often either is right, or which unit holds which item.
- To measure time and memory, the code ran on the real inputs with **made-up answers** (a random unit of each board): 93 seconds, 433 MB, gain 0.3%, a fail.
  A first form of the table, without the strongest pull, lost 1.3% there, because it trusted thin counts. The strongest pull was added for that, which makes the table harder to beat.
