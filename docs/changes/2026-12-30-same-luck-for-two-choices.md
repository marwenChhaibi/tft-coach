# The same luck for two choices

**What:** `lab/tftlab/sameluck.py` can play one spot of a game several times with the same luck. Every random draw gets its own number, made
from its name: seed, seat, round, purpose and count within that round. `play(..., same=True)` turns it on; it is off by default.

**Why:** the simulator used one stream of random numbers per seat. One extra roll moved all luck after it, so two choices from the same spot
could not be compared fairly.

**Details:** names go through sha256, not Python's own hash. A shop slot keeps its number for the cost and its numbers for the units, so the
same roll at two levels stays as alike as the odds allow. A draw without a name stops the run. Whole lobbies, units behind a condition and
swapped parts are refused, because their draws are not named.

**Checked:** 17 tests, red first. Off, 3,444 recorded simulator games come back to the last digit. On against off, 21,280 seats a side: health,
gold, level, board value, how many are still in and final place agree within chance. One mark was corrected after a first run, for a fault the
old game showed against itself, and a new run on new seeds decided. For two nearly equal choices, the final places go together at .82 (one
roll more) and .68 (ten gold less); choices that differ more will give less.

**Not in it:** augments as a choice, positions, fight augments. It makes a comparison steadier, not truer. The season loop, the bot and
the fight models are unchanged. Simulator, not proven.
