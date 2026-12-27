# Gold at the start of a round, repaired

**What:** `choice.inputs` in `lab/tftlab/choice.py` now rebuilds the gold a round begins with as the recorded gold plus interest, base income and streak gold. The streak counts the last fight, and it also pays after a monster round.
Before, it added the gold of a won fight a second time and left out the streak after monsters. `walk.py` only has its explanation updated.

**Why:** more than half of the spots at the six studied rounds had a wrong start gold: up to 2 too high after wins, 1 to 3 too low after monsters. Four tests, their tables and the walkthrough read that number.

**Checked:** new tests failed on the old code (3 of 33) and pass now; full lab suite, main tests and names test green.
On real older games, 1,149 rounds in which nothing was bought or sold were compared with the gold recorded at their end. Exact in 56% (31% before), too high in 0.4% (35% before).
The four tests were marked again with the same marks, first with the old gold, which gave the saved results again.

**Limits:** within 1 gold in 77% of those rounds, not the 90% hoped for. Nearly all the rest is extra gold from traits, units or augments, which this check can't tell apart from start gold.
At 2-2 the rebuilt gold is 1 too high in 25 of 32 rounds; the six studied rounds are not affected.
The frozen tests now refuse to run on the new code, as they should. The saved old code runs them, and also the walkthrough for now. The simulator's own income rule is unchanged here.
