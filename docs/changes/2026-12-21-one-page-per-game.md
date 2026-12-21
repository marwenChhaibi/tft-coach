# One page per game

**What**
- Each game now has one page, `data/reports/<match>.html`. It merges what used to be two pages: the comparison with top players (L1) and the round-by-round page from the TFTAcademy/MetaTFT recording (with the coach's notes).
- "Fix these first" at the top lists the 3 costliest findings from both sources, numbered. The rest go under "Smaller issues".
- Ranking is by places:
  - an L1 finding uses its measured place gap on top-player boards
  - a round finding uses the L3 habit gap from your own games (average place with the habit minus without), when that gap is at least 0.05; otherwise it has only its HP cost and ranks after (HP breaks ties)
- Each source saves its part to `reports/parts/<match>.json`. The page is rebuilt from every part found, so the two commands (`coach`, `rounds`) can run in any order.
- Old `<match>-rounds.html` files become redirects to the new page, so old links still work.
- Index: one link per game (the comp), plus a column that says what the page covers.

**Why**
Two pages per game split the answer to "what should I fix?" in two, and the two lists could disagree. One ranked list on one page makes the first thing to read the most costly mistake.

**Tests**
105 tests pass in Docker. The new `OnePageTest` builds both parts for one game and checks that the round habit (6 places) ranks above the L1 finding, and that only one file is written. All 96 part files and pages were regenerated from real data.
