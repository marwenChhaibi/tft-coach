# Backend Round 4: lobby analysis (21 Dec)

## What
- `tftcoach/lobby.py` (new, tested in `tests/test_lobby.py`): lobby games from MetaTFT recordings (every
  player's board at every stage) and from tft.db Riot matches with your puuid; comp = carry; contest buckets
  (0 / 1 / 2+ others on your carry at 3-2, 4-1, end) for you and for every lobby player; the contest rule
  (only with >= 5 games per bucket); open / crowded comps scored strength x (1 - lobby share) x your result;
  who finished above you and how their boards differed at 3-2 / 4-1 / 4-5; one game's 8 boards and the
  winner's timeline against yours; unit cost from Riot rarity when your boards never priced a unit.
- `GET /api/lobby?set=`, `GET /api/games/{id}/lobby`, and two `source: "lobby"` entries in `/api/profile`
  advice (`backend/app/state.py`, `backend/app/main.py`, tests in `backend/tests/test_round4.py`).
- Contract in `frontend/API-NEEDS.md` under "Round 4".

## Why
Marwen asked to look at the other players in his games and use what we know: which comps his lobbies
leave open, whether sharing his carry costs him places, and what the players who beat him did differently.

## Real data (21 Dec)
- 58 games with lobby data: 49 MetaTFT games with stage boards (48 Set 18, 1 Set 19) and 9 Riot matches
  (Set 19; names merge with the recordings 7/7). His puuid comes from a placement vote.
- Set 19 (default): 10 games, 80 players, 39 comps. Open: Nidalee 0.49, Kai'Sa 0.48, Mel 0.41 (challenger
  strength, his factor neutral: he has < 3 games with them). Crowded: Seraphine Indie and Zeri (4 boards
  each, 5.7%). Contest at 3-2: 0 others 7 games avg 3.14, 1 other 3 games avg 5.33; too few for a rule.
- Set 18: 48 games. Contest at 4-1: 2+ others on his carry 5 games avg 5.4 vs 4.0 uncontested (38 games);
  every lobby player: 4.4 vs 4.4. So being contested hurt him more than it hurts the lobby. No open comps
  (challenger / Diamond+ data is Set 19 only). Beat him most: Sivir 10, Sentinel 9, Draven 9.
  Players above him were ~0.3 levels lower at 4-5 and had ~0.6 more 2-star units.
- All sets: with 1+ others on his carry at 3-2 he averages 5.7 vs 4.0 (6 vs 52 games).
- Unit costs: 32 of 171 lobby units have no cost (Set 18 units and summons; Riot rarity covers Set 19).
