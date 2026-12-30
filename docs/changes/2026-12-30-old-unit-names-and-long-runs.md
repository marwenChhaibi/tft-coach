# Old unit names joined when games are loaded, and long runs in small pieces

## 1. Old unit names (`lab/tftlab/oldnames.py`, `lab/tests/test_oldnames.py`)

**What.** Ten of the 574 recorded games we teach from name some units as in the set before (`DA_Taric18` for `DA_Taric19`; 24 such
names). `join` gives them today's name on both boards and the bench. In those games the stored traits, and the site's chance to win, are
of the set before too. They are left out of every round of such a game.

An unknown unit name stops the loading, and all unknown names are printed.

**Why.** A unit under an old name had no price. It could not be sold, took no copies from the pool, and no fight model counted it.
On 30 recorded fights with such units, the chance to win of the quick model went from .464 to .777 once the names were right, and of
the slow model from .518 to .785.

**One list.** `OLD` and `NOT_UNITS` are the list that was judged on 28 December and that our checks use. The private job that loads the
games compares the two lists and does not start if they differ.

**What did not change.** Nothing calls `join` by itself: a run has to load its games through it. Results made before keep their old
loading. The bot, the simulated game and the fight models were not edited.

**Checked.** Ten tests on made-up games; six of the first nine failed before the repair was written. On the recorded games: 574 loaded,
10 joined, no old name left, 22 trait names of the set before gone, the same 532 games and the same spots for each of the seventeen
questions, and the same traits for every priced unit without the stored traits of the ten games.

**Known and not repaired.** Nine of the ten matches are also there in a second, good recording. The bot and its rivals learn from those
nine twice.

## 2. Long runs (`lab/tftlab/pieces.py`, `lab/tests/test_pieces.py`)

**What.** Plays the known-answer questions in small pieces, each saved whole or not at all. After a stop only the unfinished pieces are
played again. The luck of a game hangs on the game and the number of the luck, not on the piece, the order or the number of processors.
The log shows the piece, its time and its number of fights, never an answer. The results open once, when all pieces are there. Except
for questions 3 and 12, a run refuses to start without a written word that names the image and the number of lucks.

**Why.** The one real run takes more than a day.

## 3. The door for heavy runs (`scripts/idle.ps1`, `lab/tests/test_blocks.py`; both are shared tools)

- With a file `while-working.txt` in the folder of the jobs, a job gets 6 processors while somebody is at the PC and 11 after ten quiet
  minutes, changed while it runs. Without that file nothing changes: a job runs only when the PC is free.
- A job that ended because it was stopped is started again, up to 60 times.

**Limits.** Simulator, not proven. Fight augments, positions and encounters are not in it.
