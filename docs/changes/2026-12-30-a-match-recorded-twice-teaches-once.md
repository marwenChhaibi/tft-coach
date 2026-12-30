# A match recorded twice teaches once (`lab/tftlab/twice.py`, `lab/tests/test_twice.py`)

**What.** `once` takes the games a bot and its rivals learn from and leaves out the second recording of the same seat: same player, ends
less than 5 seconds apart. The good recording stays (`spoiled` names those with a known fault, such as old unit names); of two alike the
longer one, then the first id. If two such recordings do not agree on gold, level, health, kind of round and result, the loading stops.

**Why.** Such a match taught every choice and every defeat twice. Among the 574 recorded games there are nine: in each, one recording is
good and the other has old unit names. The nine extra ones held 212 of 13,391 rounds learnt from, 1.6 of every hundred.

**Two players of one lobby both stay.** There are 14 such lobbies. Their choices are their own. What they have in common was already learnt
once: a fight teaches the health lost only from the loser's side, and a rival's board is never learnt from the other seat. Of 5,384 lost
fights none is counted from two seats. A test now holds that.

**What did not change.** Only the learning. Nothing calls `once` by itself: a run has to load its games through it. Which copy is played
from stays with the older rule, so the same 532 games and the same spots are used for each of the seventeen questions. The bot, the simulated
game and the fight models were not edited, and results made before keep their old loading.

**Checked.** Eight tests on made-up games; five failed before. On the recorded games: 565 of 574 teach. Learnt from in the three thirds: 414, 319
and 397, before 423, 328 and 397.

**Not seen here.** Augments, positions and encounters play no part in this change.
