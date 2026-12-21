# Backend: Set 19 lobby data, Riot backfill, one list per comp (21 Dec)

## What
- **MetaTFT Set 19 lobby boards.** Set 19 recordings no longer write `board_players` (49 of 50 lack it,
  under no other key). `metatft.to_timeline` now reads the stage boards from each PVP round's
  `matchup_boards` (`player_board` = you, `opponent_board` = `match_info.opponent.name`, 7 of 7
  opponents in 47 games), and the end boards from `end_game.players[].boardPieces` (41 of 49 games;
  names match the roster, placements from `ffaStanding`). Set 18 end pieces carry no stars or items, so
  they are skipped and Set 18 keeps its last-stage boards. Real-shape tests in `tests/test_metatft.py`.
- **Riot backfill.** `sync.mine` pages your match ids (start/count, 100 a page) and fetches every one
  not yet in tft.db, stopping at the first match of an older set. It runs on every `coach` tick
  (refresh.vbs, every 5 min) through the rate-limited client (20/s, 100/2 min). The first run stored
  87 new Set 19 matches (96 ids read), each with all 8 participants. `riot.match_ids` takes `start`;
  `db.set_of(match_id)`.
- **Ranked only.** Riot lobby games are queue 1100 only; normal, Hyper Roll and Double Up are left out.
- **One list per comp.** `crowded_comps` = the 5 carries other players finished with most;
  `open_comps` = best scores among the rest. Kai'Sa could be in both before.
- **Pivot only for a real cost.** The contest rule says "pivot" only when being contested costs at
  least 0.5 of a place (`PIVOT_MIN`); under that it says it barely costs you and to stay.

## Why
Set 19 lobby had 10 games (1 MetaTFT, 9 Riot) of ~49 played, so no contest rule could be said. Now:
Set 19 has 65 lobby games (51 MetaTFT, 56 Riot ranked, merged by name) and a rule at 3-2: 22 contested
games average 4.4 against 4.3 in 43 uncontested, so being contested barely costs you. Set 18 is
unchanged (48 games, 4-1 rule: 5.4 contested vs 4.0, 5 and 38 games). The 0.13-place Set 19 gap would
otherwise have read as "pivot", which the numbers do not support.

## Tests
tftcoach 162 OK, backend 47 OK (all in Docker, --rm).
