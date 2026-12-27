# Which encounter a game had

**What:** a new module `lab/tftlab/encounters.py`. It marks each older challenger game with one of seven encounters, or "not known", "two marks" or "no recording".

**Why:** Cheaper Levels changes levelling, and others hand out items or anvils. Tables that teach a bot need to be able to leave such games out, and reports can show a result with and without them.

**Checked:** 7 tests on made-up recordings, with the edges of every mark. On the open games, all 924 flags equal the marks found by hand before, and no game has two marks.

**Limits:** 18 of the 25 encounters leave no clear mark, so "not known" never means "no encounter". No final place or fight result is read, and nothing ranks encounters. The table is private, in `data/lab/encounters/`.
