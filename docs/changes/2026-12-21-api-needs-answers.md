# API: fields the frontend asked for, open questions settled, real-data check

## What
- `/api/challengers`: each `comps` entry has `carry_name`; each `comps_thin` entry is now
  `[carry, mine, theirs, carry_name]`.
- `/api/challengers`: unit ids in challenger round boards are mapped to the set's ids before the
  comparison, so old-id games (`DA_18_D`) count under the same carry as `DA_D19`. Before, they
  could show up as a separate comp.
- `/api/plan`: each habit has `rule`, the same text as `tftcoach.plan._rule`.
- `?set=unknown` (also `none`, `null`) is accepted: games with no set. There are none, so it is
  always empty.
- `frontend/API-NEEDS.md`: an answer under each of the 9 points (set values, time units, trait
  `tier`, `debrief` format, finding `cost`, Set 19 augments), plus the real-data screen check.
- Tests: 14, all pass (`docker run --rm --network none tft-coach-api python -m unittest discover -s tests -t .`).

## Why
The frontend (`ec123af`) listed 9 open API points in `frontend/API-NEEDS.md`. Two needed fields;
the rest needed a written answer.

## Real-data check
`docker compose up -d --build`, then every screen at 127.0.0.1:8780 in the browser pane, then
`docker compose down`. All screens load real data, no console errors. Three frontend issues,
written in `frontend/API-NEEDS.md`: "All sets" sends no `set` and so shows Set 19; the augments
empty text blames MetaTFT though Set 19 has no augments at all; the Plan tab counts all 97 games
while the page shows Set 19.
