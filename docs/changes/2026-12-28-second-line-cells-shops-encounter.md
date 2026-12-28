# Stored games now also keep cells, shops and the encounter flag

**What:** `lab/tftlab/line2.py` writes a second line for every stored game, in a file of its own
(`data/lab/<store>-2.jsonl.gz`): the cell of each of the player's units, every shop with what was bought, and the flag of
`encounters.py`. `scripts/refresh.vbs` runs it without network after each download, at least once a day, never while a game
is open; a failed run is tried again after an hour. The same step first adds your new games to the store, which until now
only happened by hand. In that step `fights mine` changes a stored game only when a fuller copy turned up, and it leaves the
price list alone.

**Why:** The recordings hold all three, the store dropped them, so positioning and encounters could not be read from it
(roadmap step 21).

**Checked:** On the real store, 2,308 of 2,399 challenger games and all 120 of your own games got a second line; the other
91 have no recording left. Across the 927 bot games that got one, no unit lacks a cell and no cell holds two units, and the encounter flag
equals the earlier encounter list for all 927. The old challenger file, the price list and all frozen files are byte for byte the
same, and the counts of twelve lab programs give the same output before and after. Made-up games test each case, also a missing
recording, a round recorded twice and a board that no longer matches.

**Limits:** Only your own cells, not the rival's. "Not known" is the flag of most games and never means that there was no
encounter. Augments stay absent: the recordings leave them empty. Changed prices still need `fights mine` by hand, on patch day.
The daily step starts on 30 December, because the downloads are being measured on the 29th. No program uses the second
line yet.
