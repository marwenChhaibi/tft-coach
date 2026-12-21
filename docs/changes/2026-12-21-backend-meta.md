# Backend Round 3: meta route (openers, comps to play, what to build)

What:

- `GET /api/meta?set=` returns `sources`, `openers`, `comps` and `items`, all counted from games
  (`backend/app/meta.py`, `State.meta_of`). The contract is in `frontend/API-NEEDS.md` under "Round 3".
  - An opener is the 2 strongest units at 2-1 (most items, then stars, then cost) plus the most common
    third unit. The brief asked for 3 units, but 3-unit sets almost never repeat (104 different sets in
    113 challenger games). `starters` groups openers by the single strongest unit. Each needs 5 or more
    challenger games and gets its average place, top-4 rate, stage-2 win-streak rate, most
    common first finished item and the round it lands, plus your own games with the same opener.
  - A comp is a carry, as in L6, with 5 or more games. Each comp gets: core units (on at least 60% of
    final boards), the top 3 three-item sets and top 5 single items on the carry, item sets on the other core units, active
    traits (from the trait model), the median rounds of level 7, 8 and 9, the median biggest-roll
    round, play rate, your own games and `guide` lines. The guide lines are templates filled from
    those numbers.
  - Items lists each finished item's best holders, first-slam rate and the tactics.tools Diamond+
    numbers.
- `backend/jobs/challenger_boards.py` writes `data/challengers/boards.json`. The L6 store keeps only
  numbers per round, not units, so this job fetches each challenger game file again once:
  - It fetches only games already in `games.json` that have no boards yet.
  - It sends one request every 2 s, stops at the rate limit and tries again an hour later.
  - It waits while L6 runs.
  - It counts only game files against its cap.
- `scripts/refresh.vbs` runs it right after L6, in the same chain.
- `backend/NEEDS-FROM-TFTCOACH.md` item 6: if `challengers.compact` kept the boards itself, this job
  could go.
- Field names match the frontend's draft where cheap (`key`, `name`, `top4_rate` in `yours`, `cost`
  on every unit); the rest is in the differences table in API-NEEDS.
- Real data: boards for 116 of 197 challenger games (MetaTFT rate-limited the rest; the next refresh
  goes on). That gives 1 opener, 8 starters, 15 comps and 56 items.
- Tests: `backend/tests/test_round3.py` has 12 tests (the job against a fake site; openers, comps and
  items on fixtures). All 36 tests pass in Docker.

Why: Marwen asked to see "the best starters, what to build and so on". tactics.tools has no public
comps or openers file (four candidate URLs return 404), so the challenger round boards are the only
source of openers.

Follow-up (same day): `items[].diamond.top4_rate` was tactics.tools' percent (50.86); it is now a 0-1
share like every other `top4_rate` (`meta.pct_share`). Reported by the frontend.
