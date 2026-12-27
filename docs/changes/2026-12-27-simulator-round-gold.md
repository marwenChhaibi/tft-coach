# Gold in the season simulator, repaired

**What:** three rules changed in `lab/tftlab/season.py`.
- The gold of a won fight is paid when the fight is over, once, and the round's log shows the gold after it, as the recordings do. Before, a start round could pay it twice, and recorded games paid it twice when their extra gold was worked out.
- Streak gold is also paid after a monster round.
- The income that opens 2-2 is one gold lower.

What a plan keeps is now the gold left in the shop, without that round's win.

**Why:** the simulator's gold was compared with recorded gold that already holds the win, and the extra gold taken from recorded games made up for the wrong rules.

**Checked:** the new tests failed on the old code and pass now. Two older tests expect one gold less in what is kept, because their made-up fights are won. The line that said a streak pays nothing after monsters was wrong and is replaced.
On real older games of the 30 teaching players, rounds that open 2-2 match exactly in about two of three, and none of the groups leans below zero. With the old rule most were one too high.
Today's simple plan was played again from 208 real starts of the same players. The averages outside the limit were 17 before and 17 after; the cases with too few plays inside the usual range went from 8 to 6.

**Limits:** this repairs the money rules, not the choices. The simple plan still holds too little gold from 3-5 and levels too late from 4-5. Saved results of the simulator are from the old rules and stay as they are.
Augments, positions and encounters are not in the simulator: any game it plays is a partial game, not proven.
