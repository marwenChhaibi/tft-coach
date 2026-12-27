# Each ranked game listed as recorded or not (27 Dec 2026)

**What**
- "Your two habits" on Home lists every ranked game since the start as "recorded" or "not recorded", newest first.
- Under it stands how far Riot was asked for games without a recording. Without a complete look since the start it says
  "Missing games not checked", never zero.
- `sync.mine` now stores when it last read all of your own games (`own_games_checked` in tft.db), and only after a complete
  run. An expired key stops the run, so the time does not move.
- `GET /api/two-habits` has two new fields, `ranked_games` and `checked_until`. The count itself did not change.

**Why:** the habits are counted from recordings, because Riot's match data has no level or loose components per round. A game
the recorder missed is known only through Riot, whose key lasts a day. The sync time stored so far (`last_sync`) is about the
top players' games, so it could not tell whether your own games had been checked.

**Known:** games played after "checked up to" are unknown until the next sync with a valid key.
