# The second copy also keeps the statistics, and no longer stops for nothing

**What:** `scripts/second_copy.py` now also copies the statistics: the collected database, the sites' statistics files, the lists of
Challenger and other ranked games, the facts of our own games, our game database and the log of requests. These files change every day, so
each changed version is kept in a folder named after the time of the run. An unchanged file is not stored again. A copied database is
opened and checked. A file that is being written, does not open or is not found is named, and the run then counts as failed.

**Why:** some of these sources may close after 10 January, and what they said earlier can't be fetched again.

**Also fixed:** `game-look.vbs` empties its file for a moment before it writes the answer. The script took the empty file for "can't tell"
and stopped, so the first copy went forward in pieces. It now looks again for up to three seconds. Only a real "no" lets it go on.

**Checked:** 14 tests on made-up files, then the real copy: 4,808 recordings and 202 statistics files, all prints the same on both sides,
also with a separate tool. A second run added nothing. One recording and the collected database were restored into an empty folder and our
own readers opened them.

**Limits:** still by hand and on the same disk. Experiments (`data/lab`), game icons and keys are not copied.
