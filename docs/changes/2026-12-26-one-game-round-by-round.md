# One finished game, round by round

**What:** `tftlab.walk` takes the newest open ranked game that has all six rounds and writes, for each round, the start, what challengers did at the same level and in the same ten of gold, the joined plan with its average miss, and what was done. One word per round: usual, unusual or can't say.

**Why:** the joined plan passed its one test as a trial, for private use after a game only. This is that use, with the limits written into the code: no plan at 3-5, no planned rolls at 3-2, never a planned board or item holder.

**Checked:**
- 14 new tests on made-up games: the choice of the game by date alone, the limits of the word (30 games, 10 players, 70%), the limits of the plan, and that a locked recording is dropped by its date.
- It stops if the game or its player is among those the models learned from.
- On real data, two rounds were compared with the recording by hand, and the challenger counts of four rounds were counted again with separate code. All agree.
- No tested file was changed, no saved result was rewritten and no locked game was opened.

**Limits:** it says what is usual, not what is better. "Similar" looks at level and gold only. Augments, loot and opponents are not seen. The average miss comes from the one test and is not a guarantee. The output is private and stays out of the repo.
