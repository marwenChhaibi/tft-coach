# Levels and gold: what you could have done better

**What:**
- Every recorded game has a new card, "What you could have done better". It says when level 7 (3-5) or level 8 (4-2) was
  affordable but not bought, when gold was kept while losing, and when pairs were left without a roll. Each line gives the
  health it cost and what the gold would have paid for. Reroll comps (carry of 3 gold or less) skip the level rules.
- Improve has a new tab, "Levels & gold": six rules for the next game, your level and gold timing next to challengers,
  your place with and without level 8 at 4-2, and how often each mistake happens. The API is `/api/tempo`.
- Recorded rounds now keep the XP and the bench, which these checks need (`tftcoach/tempo.py`).

**Why:** on comps with a 4 or 5-cost carry, you are level 8 at 4-2 in 42% of games and challengers in 86%, and you keep
45 gold there against 23. You place 3.17 on average when you are level 8 at 4-2 and 4.32 when you are not.

**Checked:** Python, API and frontend tests pass in Docker, and the new pages were opened on the real games at 1280 and
375 px.

**Limits:** post-game only, nothing is read from a running game. Challengers level earlier for other reasons too, so the
comparison is a habit to copy, not proof. In your games the pairs mistake does not go with a worse place (7 games only).

**Not changed:** the findings, habits and plan, and their numbers.
