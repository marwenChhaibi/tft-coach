# Who holds the item: test page and code, not run yet

**What:** a new module `lab/tftlab/holders.py` with its rules in `docs/tests/who-holds-the-item.md`. A finished item is seen on the board for the first time: which unit wears it?
A small model against "the unit on this board that most often holds this item". Commands: `count`, `examples`, `freeze` and one `judge`, ever.

**Why:** item choices are the next step of the plan after the shop. The plan had two questions. "Build now or wait" is left out: for only 18% of new items do both components
leave the loose list in the round the item appears, and 28% of the pairs that leave never show up as an item. The page has all the numbers.

**Checked:** full lab suite green, 461 tests (9 skipped). 30 of them are new, on made-up boards. They give the new item to each unit in turn, change the other items of the round, later rounds, the player and the place, and no input moves.
Counts on the real games: 9,479 spots, 986 games, 48 players, every item 73 times or more. A trial with made-up answers: 93 seconds, 433 MB, and it fails, as it should. No score on real answers was computed.

**Limits:** the board is the one at the end of the round, not at the moment of the build. So a second version that knows nothing of that round is shown beside the result, not judged. "Seen for the first time" also takes in items that sat on the bench or came finished.
It says what is usual, never what is better. A second person checked twelve examples; the wording of the page follows the remarks.
