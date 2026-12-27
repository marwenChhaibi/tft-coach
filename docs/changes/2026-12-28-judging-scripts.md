# The copy bot's judging and practice scripts

**What:** `lab/judging/`: `judge.py`, the script that compares one copy bot version with the 20 players set aside for judging, and 14 scripts of the practice around it, until now only in the private data folder. `judge.py` is rewritten: the round in which a game ends is left out on both sides, in every mark, average and side count; the count with every logged round is still printed, labelled "NOT JUDGED". An announcement now also fingerprints every module the run loads, the games, the prices, the fight model, the encounter list and the marks. Also added: `replay`, only after a pass, with a fight model that never saw a lobby of the 20 players.

**Why:** recordings do not say the gold of a player's last round, so counting that round for the bot only was unfair. The scripts belong next to the code they judge, where a commit names them.

**Checked:** 18 tests for `judge.py` on made-up games: the last-round rule on both sides, pass, near and fail, each mark, the split of the players, and what a run refuses (not announced, anything changed since, a used try, a fourth try, a replay without a pass). One rehearsal on ten practice players ran to the end: "near", 4 of 24 rounds missed. Version 1 still plays 458 of 458 games exactly as at its own commit. The scripts hold no player names, match ids or private paths.

**Limits:** no judged run yet; the rehearsal only shows that the script runs, because its players also chose the settings. `replay` has a test for which fights it leaves out, but has not been run. The practice scripts have no tests of their own. Simulator, not proven, partial games: augments are not chosen, encounters and positions are not in it.
