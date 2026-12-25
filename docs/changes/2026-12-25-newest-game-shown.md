# The newest finished game is shown, whatever the queue or the source

**What:** `GET /api/games?queues=all` and `GET /api/card/last-game?queues=all` also give normal games, and games that only
Riot's match list has. Without the parameter both choose the same games as before.

- Fields added: `queue` (`ranked` or `normal`), `recorded` (`true` or `false`) and `last_round`. `last-game` gets them, with
  `level_end` and `board` (the final board), only with `queues=all`: the card refuses an answer with fields it does not know.
- `recorded: false` means no recorder has the game: place, final board, level and last round come from Riot, and `rounds`
  is empty. No round is ever made up. Its habit is `no_data`; a normal game's is `not_standard`.
- A game in both sources is listed once, as the recorded one. Some recordings have no Riot match id: those are matched by
  queue, place, last round and time (`backend/app/recent.py`).
- `progress` now counts normal and unrecorded games in `left_out`, never as missed.
- The API copies `tft.db` only when no job is in the middle of writing it, and waits up to a minute for that. A copy taken
  during a write could be half old and half new, and loading then failed with "database disk image is malformed".

**Why:** the card showed an old game as the last one. The newer games were recorded in full, but they were normal games
and the reader took ranked ones only.

**Checked:** backend tests, with made-up games. On the stored games: every game once in the full list; ranked list, unit,
comp, trait, augment, item, habit, tempo and lobby answers the same before and after; the progress blocks too. Riot and the
recorders gave the same place and last round for every game both have. The malformed copy came up with the old code and
the new code while a job was writing; the waiting copy has a test of its own.

**Limits:**
- The app and the card must ask for `queues=all` to show these games.
- Hyper Roll, Double Up and other modes are still left out.
- Two games with the same queue, place and last round that ended within about 30 minutes of each other could be taken for
  one, only when the recording has no match id.
