# The gate 2 split no longer moves with a download

**What:** The judging and practice scripts keep only a fixed list of 995 game ids before they sort the players into 30 who teach and 20 who judge. The list is in the data folder, outside git. If a listed game is missing, the scripts stop.

**Why:** Tonight's download brought older games of two new players. The first 20 in sorted order then changed: one judging player would have moved to the teaching side. The scripts noticed by their fixed counts and stopped, but no run was possible any more.

**Checked:** The list gives exactly the games fingerprint written in the announcement of version 2. The split is 421 and 574 games again. A test adds 30 new players and expects the same games, then removes one listed game and expects a stop. 458 old practice games and 574 games of version 2 come out identical.

**Limits:** `judge-version1.py` is kept as it was for the record and refuses to run on today's data. Augments, positions and encounters are not touched by this change.
