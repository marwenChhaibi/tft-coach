# Backend round 2: icons, item stats, profile with rank and best advice

**Why.** Marwen asked why the web app showed no icons, items, augments, profile stats or best advice.

**What.**

- `backend/jobs/assets.py`: a new auto-refresh step. It runs in its own container that mounts only
  `data/`, and downloads unit, item, trait and augment icons into `data/assets/<kind>/<id>.png`.
  - Sources, in order: CommunityDragon by exact id, then Data Dragon by exact id, then
    CommunityDragon by set-free name. One-champion traits use the champion's picture; emblems use
    their trait's.
  - It is polite: it checks the source versions every 12 h, downloads only files it lacks, waits
    24 h before retrying a failure, and pauses between files.
  - `data/assets/index.json` lists the source of every icon and the ids it could not find.
  - Set 19 coverage: units 94/94, items 146/146, traits 49/49, augments 0/0 (no Set 19 board has
    augments).
- `backend/jobs/rank.py`: a new auto-refresh step, run with `--env-file .env`. It writes your ranked
  TFT standing to `data/profile/rank.json`, at most every 10 min. The key is never written or
  printed. When the dev key expires, the last rank read stays, with `error` saying why.
- API:
  - New routes:
    - `GET /api/assets/{kind}/{id}.png` serves the icons offline, or 404.
    - `GET /api/items` gives item stats from end boards.
    - `GET /api/profile` gives rank, summary, best and worst comps and units, and 3 to 5 pieces of
      advice: costly habits, then the plan's best comp.
  - `icon`, `carry_icon` or `{id, name, icon}` lists now appear wherever a unit, item, trait or
    augment appears, game boards included (`item_list`).
  - `comps_thin` items get a 5th element, the carry's icon.
  - The contract is in `frontend/API-NEEDS.md`, under "Round 2".
- `scripts/refresh.vbs`: runs both jobs, hidden, after the L1 steps. They use the `tft-coach-api`
  image that `docker compose` builds.
- Tests: `backend/tests/test_round2.py` covers both jobs with a fake network, icon fields, items,
  profile, and the asset route, including path traversal. 24 tests pass in Docker.

- Follow-up: units on round boards also get `cost`, for the frontend icon badges. `frontend/API-NEEDS.md` answers the frontend's Round 2 questions.
