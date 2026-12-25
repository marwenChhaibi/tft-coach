# Lab, stage 0: one clean set of data

**What:** a new `lab/` folder, separate from the app, with the data tools the next stages build on:
- `fights`: downloads challenger recordings one request at a time, about 3 seconds apart, and can resume. It keeps the raw files and stops
  if the site says to slow down or refuses. It also turns recordings into one row per fight, with both boards.
- `names`: player names are replaced by a salted code in the lab's files.
- `patches` and `stamps`: every match and recording gets a patch and a period, or the word "uncertain" with the reason. One dated table,
  one cut time (19:00 UTC, the time on the patch notes page).
- `lock`: the newest 20% of games by date are locked. The loaders refuse them unless they are opened on purpose, and each opening is logged.
- `table`: prints the data table of the plan from the files.
- `costs` and `strength`: the unit costs, and the trial fight model that was already there.

Two notes that said "Set 19 has no augments" are corrected: the recordings we read do not contain them.

**Why:** the later stages compare games, so they need one agreed set of games, no patch mixed up with another, no player names, and
some games nobody has looked at yet.

**Checked:**
- 1,308 challenger games with both boards for every fight kept (25,993 fights, 51 players). The aim was 1,000.
- The last download added 1,207 games, with no failure.
- 5,823 of 5,823 rows carry a mark: 5,439 sure, 384 uncertain.
- Set 19 fights usable: 27,578 from 1,387 games.
- Locked: 16 of 79 own games, 262 of 1,308 challenger games, 608 of 3,036 matches. Opened 0 times.
- Tests, in Docker without network: lab, core, API and web, all green. One of them fails if a tracked file contains a player name, a full
  Riot id or a player's code. It reads the names from the ignored data folder.

**Limits:**
- Almost all fights are from 19.2b (25,042). There are 743 from 19.1 and 121 from 19.2, too few to compare the periods.
- Riot's own version number is unusable in every stored match, so the patch comes from the time of the game. Games around a patch change
  are uncertain, and so are Set 18 games, which have no dated table.
- The raw recordings contain player names. They stay in the ignored `data/` folder. The raw files of the first 91 games were not kept.
- The lock prevents mistakes. It does not stop someone from reading the files directly.
- Some player names are ordinary words. Each one found in a tracked file was looked at and written down in an ignored file.
- The trial fight model is not proven. That is stage 1.
