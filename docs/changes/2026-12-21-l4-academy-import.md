# 2026-12-21: L4, round-by-round reports from TFTAcademy

## What

- `tftcoach/academy.py`:
  - copies `%APPDATA%\TFTAcademy\tft-events.db` together with its `-wal`/`-shm`;
  - replays each finished game's events into one record per round: gold, level, units, rerolls, XP buys, health, result, opponent, augments, bench items, and every lobby player's health, level and rank;
  - works out every player's final place;
  - computes a per-round benchmark from the players who finished top 4 in the user's lobbies.
- `tftcoach/rounds.py` (findings, each costed in health lost):
  - lose streak;
  - behind on levels;
  - levelled ahead but losing;
  - fought with 60+ gold;
  - empty board slot;
  - components idle on the bench.
  - `across()` summarises recurring patterns over all games, as a start on L3.
- `report.py`:
  - a `<match>-rounds.html` page with HP and level charts (you vs the lobby's top 4, with hover tooltips), roll-downs, augments and a table of every round;
  - the index now links both report kinds per game and shows an "Across your games" block.
- CLI: `tft-coach academy [--db PATH] [--last N]`.
- 22 new tests (`tests/test_academy.py`); 41 total, all passing in Docker.

## Why

The Riot API only has end-of-game data. It cannot say when the user rolled or levelled. The user's TFTAcademy install had already recorded 8 ranked games (3–4 Sep 2026, Silver III → Gold IV) round by round, so the timeline layer could be built from data that already exists, without screen capture and without a Riot key.

## Choices checked on the real games

- **The original db is never opened:** it is copied first. The `-wal` must be copied too. Without it, the last game showed no final placement (5 MB of unmerged writes).
- **Unit count:**
  - The first run flagged "empty board slot" in 5 of 8 games.
  - The game's own end-of-game board snapshots showed one more unit in each flagged round. The live board feed misses summons and transformed units.
  - The count now comes from the snapshot, and the finding only fires on snapshot rounds.
- **Missing results:** some rounds have no result event. They are filled from health: a PvP loss always costs health, and a PvP win never does.
- **Banked-gold threshold is 60, not 50:** holding about 50 for interest is correct play.
- **Thin reference points are hidden:** reference rounds with fewer than 8 top-4 samples are not drawn or compared. In late stage 6 only a few top-4 players are still alive, and their average is noise.
- **Over-levelling finding:** a 6th-place game first showed "nothing stood out", but the user was level 8 at 4-2 (top 4: 6.8) and losing every round. That is why the "levelled ahead but losing" finding exists.
