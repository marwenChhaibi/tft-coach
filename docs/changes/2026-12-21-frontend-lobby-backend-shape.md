# Frontend: Lobby reads the backend's Round 4 shape

**What**

- `api/lobby.ts` now reads the shape `tftcoach/lobby.py` builds, and still accepts the earlier frontend draft:
  - `lobby_meta`, `open_comps` and `crowded_comps` rows are matched by carry.
  - An open comp nobody played in his lobbies (0%) is added to the scatter.
  - When there are too few challenger games, strength falls back to Diamond+, and the card then says "Diamond+" instead of "Challengers".
  - `contest.buckets[stage].you|everyone["0"|"1"|"2+"]` becomes one row set per stage (3-2, 4-1, final board). The chart opens on the stage named in `contest.rule.stage`, and the rule comes from `contest.rule.text`.
  - "Who beats you" rounds come from `beat_you.comps[].stages[st]`, compared with `beat_you.stages[st].you`. These are averages, so the table shows one decimal.
  - The game lobby reads `you`, `contested_with_you`, units given by `id`, `timeline[].them` and `compared_with_placement`.
  - "Other players" is `players − games`.
- Lobby screen:
  - The contest chart gets a stage switch ("At 3-2 / At 4-1 / Final board"). `ChartCard` has a new `controls` slot so the switch stays visible in table view.
  - Trait chips are hidden when a comp row has no traits; the backend's rows have none.
- Game page: when he won, the comparison is with 2nd place's board instead of being hidden.
- The mocks now produce the backend's shape. The tests cover that shape, the old draft shape, and the stage switch: 61 pass.

**Why**

The backend's uncommitted Round 4 code (`tftcoach/lobby.py`, `backend/app/state.py`) returns different field names and a per-stage contest from the draft in a6ffc0c. Without this change, the Lobby screen would show empty cards once the backend ships.

**Checks**

- Docker typecheck is clean, and vitest passes 61 tests in 7 files.
- After rebuilding `web` (`--no-deps`), the browser shows /lobby and /games/… correctly in mock mode.
- **Not checked on real data yet:** the backend has not committed Round 4, and the live `/api/lobby` returns 404.
