# One question about early rivals, ready to be tried on made-up games

**What:** `lab/tftlab/rivals.py` asks one thing: do Jax starts finish worse when an opponent showed Jax or Seraphine from 2-1 to 3-1? `madeup_rivals.py` tries it on made-up games with a known gap.

**Why:** in the older games this was the largest gap of many, so it needs new games. First we must know what about 2,500 games can show.

**Fixed before the first run:**
- Go on only if a gap of 0.8 places is found in at least 80% of the sets at 2,500 games, and a gap of 0 passes in at most 5%.
- One look, from 7 January 2027 08:00 UTC, at games that ended by 5 January 13:00 UTC, and only with 2,500 games or more.
- The look needs a written OK, and a crash uses it up.

**Page:** `docs/tests/early-rival.md`, a draft.

**Not done:** the made-up check has not run, nothing is frozen, and no unseen game was opened.
