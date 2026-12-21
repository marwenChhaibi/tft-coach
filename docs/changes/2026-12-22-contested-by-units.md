# Contested check counts shared units

**What:** On a game's Lobby card, a rival now also counts as contesting you when their end board shares at
least 4 units with yours and at least half of your distinct units. The card says how many ("shares 6 of your
8 units"; hover for the names). `/api/games/{id}/lobby` gains `your_units`, and `contested_by` and
`shared_units` per player. The old rule (they played or held your carry) still applies.

**Why:** The check only compared main carries. In a game where the 6th-place player had 6 of the same
8 units, it said nobody contested you.

**Why half the board:** across 56 real Set 19 games, 374 of 392 rivals shared 0 to 3 units, so sharing half
a board is rare and means the same comp.

**Checked:** unit, API and web tests pass. On the 56 games, flagged rivals went from 7 to 17 and none was lost.

**Not changed:** the Lobby page's "does being contested cost you" chart still counts rivals on your carry only.
