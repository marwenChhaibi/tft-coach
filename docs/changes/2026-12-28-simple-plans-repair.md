# The simple plans no longer change what the copy bots learned from

**What:** `Teacher.money` in `lab/tftlab/copybot.py` now gives out a copy of the taught round. Before, it gave out the stored round itself. Nothing else
changes: not the plans' rules, not the copy bot, not the marks.

**Why:** the first run of the simple plans (seeds 231 and 232) was wrong. A plan replaces the experience, the rolls and the gold to keep of the round it
copies, and it wrote that into the shared record. Every later copy bot in the same process could then draw a plan's choice instead of a real player's, and
the result of a lobby depended on the lobbies played before it. That result is void, whatever its numbers say.

**Checked:** new tests, red on the old code: everything common to all seats is the same before and after lobbies with each kind of seat and with all kinds
together, and a money choice that was given out can be changed without touching the record. A lobby also gives the same result alone and after others.
On real games (seed 230): 900 lobbies with plans come out the same on 3, 6 and 9 processors and when each block of 50 is played alone.
With copy bots only, nothing moved: the whole Mark 0 run (10000 lobbies) and 111 of the 432 starts of the 20-gold check equal the saved results.
Also on real games, 50 lobbies of each kind of seat in each of the three groups: of the 31 parts common to all seats, the old code changes one, the
taught rounds, and the repaired code none. The 111 starts are a part of the 20-gold check, not all of it. Full suite: 772 tests, 771 green; the
names test failed on a word in two review files that were being edited at that moment, and is green on the committed files.

**Limits:** Simulator, not proven. The older repeat test missed this because its made-up starts were too poor for a plan to write anything; the new
starts are rich. Both runs of the simple plans must be played again. Augments are only extra gold, positions are the usual cells, encounters are missing.
