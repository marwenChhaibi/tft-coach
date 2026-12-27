# Where units stand

**What:** a new module `lab/tftlab/places.py`. At 2-5, 3-2, 4-2 and 5-1 it counts the row and side of the main carry and the main tank, corners, and how far apart the units stand.
It counts by round and by player, splits melee and ranged carries, and sets your own open ranked games next to challengers with a range for each gap. `units` makes the small unit table once, `count` does the rest.

**Why:** the recordings hold a cell for nearly every unit, and nothing used it outside the fights. This needs no fight model and no new games.

**Checked:** 23 tests on made-up boards: neighbours on the hex board, mirrored boards, ties, sizes, and players with equal habits, who rarely look different.
On the open 19.2b games: 95% of the fights have cells for both boards, every recorded unit has one, and no two stand on one cell. The player's cells agree with the second copy in the same recording. Full lab suite and names test green.

**Limits:** it says what is usual, never what is better; no fight result is read. The definitions stand at the top of the module and were written before the first count.
Two wording rules were tightened after it, and both only take hints away. The recording has no time for the board, so a last-second move can be missing.
The opponent's left and right differ between the two copies, so only the player's own board is counted. The output and the unit table are private, in `data/lab/places/`.
