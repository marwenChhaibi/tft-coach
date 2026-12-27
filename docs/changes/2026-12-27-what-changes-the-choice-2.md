# Which fact changes the choice: a narrower second version

**What:** A new page, `docs/tests/what-changes-the-choice-2.md`, asks 13 questions instead of 29: health and two-star units at five rounds, pairs at 3-2, 3-5 and 4-2.
Everything else gets "can't say yet: too few players to tell". All six facts stay in the model. The range is widened for 13 questions with the same rule as before.
The proof on made-up choices has new seeds and one more kind of set: only a fact we don't ask about is behind the choices, and no other fact may be blamed for it. The mark for finding the planted fact now holds for each fact alone.

**Why:** The first version missed that mark. Its own table showed which questions 48 players cannot answer. Asking them only widened the ranges for the rest.

**Checked:** The tests of this code and the full lab suite are green in Docker. The spots are the same as before; no real choice was compared with any fact.

The new proof was scored once and passed every naming mark: no fact named in 300 sets with nothing to find, 30 of 30 planted facts found, and none of 400 sets blamed the wrong fact.

**Limits:** Nothing real was run. Changes under 10 to 15 points out of 100 are mostly missed, and pairs at 4-2 need about 40. Health and streak can still be mixed up. This is the last version on these games.
