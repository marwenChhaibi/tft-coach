# Backend: a read-only JSON API on 127.0.0.1:8765

**What**
- `backend/` is a FastAPI app that serves your games and stats as JSON for the new frontend. It is
  read-only, and it imports `tftcoach` without changing it.
- Routes (every list and stat route takes `?set=`; the default is the newest set, `all` means
  every set, and anything else returns 400):
  - `GET /api/health`
  - `/api/sets`
  - `/api/summary`
  - `/api/games?limit=`
  - `/api/games/{match_id}`
  - `/api/units`
  - `/api/comps`
  - `/api/traits`
  - `/api/augments`
  - `/api/challengers`
  - `/api/plan`
  - `/api/quiz`
  - `/api/habits`
- Root `docker-compose.yml` has two services:
  - `api` (built from `backend/Dockerfile`), on 127.0.0.1:8765.
  - `web` (built from `frontend/`), on 127.0.0.1:8780, with `/api` sent to `api`.
- Run it with `docker compose up -d api`. Stop it with `docker compose down`.
- Today: 97 ranked games. **Set 19 has 49 games** (13 to 21 Dec). **Set 18 has 48** (3 to
  15 Sep): 40 labelled by the recorder and 8 worked out.

**How**
- **Mounts.** TFTAcademy (`%APPDATA%\TFTAcademy`), the MetaTFT IndexedDB blob and `data/` are
  mounted read-only. `tft.db` is copied to a temp folder before it is opened, because
  `DB.__init__` writes. The API never calls MetaTFT or Riot; it reads only what the auto-refresh
  already put in `data/`.
- **Loading.** Everything is computed at start-up, which takes 3 s. Every 30 s the API takes the
  `refresh.fingerprint` of all its sources (recorders, `tft.db`, the challengers store, debriefs,
  reports, names, tactics stats). When the fingerprint changes, it rebuilds. If a rebuild fails,
  it keeps serving the old data and shows `reload_error` in `/api/health`. Trait models are
  cached by the `tft.db` fingerprint.
- **The 8 games with no set.** These are the TFTAcademy games recorded before it wrote a set. Each
  game's set is worked out in this order:
  1. Unit ids carry the set number (`DA_18_Kennen`, `TFT18_Jinx`, `DA_Kennen19`); the majority vote
     of its units decides. All 8 games resolved this way, as Set 18.
  2. Failing that, the set of the recorded game nearest in time.

  `/api/sets` reports how many games of each set were worked out (`derived`), and every game
  carries `set_from` (recorder, units or date). Old ids such as `DA_18_X` are renamed to the set's
  ids (`DA_X19`) when that id exists.
- **The final board.** It is the end-of-game board when MetaTFT has one (with star levels, items
  and price), otherwise the last round's board. A unit's cost is the most common end-of-game price.
- **Comp = the carry plus its two strongest active traits.** "Strongest" means highest colour
  first, then most units. One-unit traits (headliner and unique traits) are skipped, because they
  say nothing about the comp. The two trait ids are sorted, so the same comp always gets the same
  key. Example label: `Jinx · Ionic Spark / Frontman`. The carry is `challengers.main_carry`, the
  unit holding the most items. This splits "Jinx reroll" from "Jinx fast 9" when the traits
  differ, which carry-only would not, and it stays readable in a table, which the full board
  would not.
- **Traits.** Neither recorder writes traits, and the patch cache has names only.
  - Games that are in `tft.db` (6 so far) use Riot's traits.
  - The others use traits inferred from the Riot boards in `tft.db` (5,737 Set 19 boards):
    - Breakpoints are the smallest unit count Riot shows for each colour.
    - A trait's members are the unit set that best reproduces Riot's count on every board, found
      by local search. Boards without the trait must stay below its first breakpoint.
    - Emblems are matched without case (`DA_IllBeats19_Emblem` belongs to `DA_Illbeats19`).
  - Results: every trait right on 54% of boards, the top-2 comp traits right on 86%, and 4 of the
    6 Riot-checked games of yours exactly right. KDA is the weak one: Riot counts it up to 13.
  - Set 18 games have no traits, because `tft.db` has no Set 18 boards.
  - The fix for both is a champion → traits table in `patchdata`. It is listed in
    `backend/NEEDS-FROM-TFTCOACH.md`.
- **Stats.** Every stat is per game on the final board: games, average place, top-4 rate and wins.
  Units add `as_carry`, traits add `avg_tier`, and comps add `trait_ids`. Days are Paris days.
  Lists are sorted by games, then average place.
- **Set 19 has augments, but our data does not hold them.** Riot's match data omits them and no
  recorder pick is stored, so `/api/augments?set=19` is `[]`. Set 18's are there. (Corrected 25 Dec 2026:
  this line used to say the set has none.)
- **Challengers.** `/api/challengers` is `challengers.build` on the newest set. The local store is
  empty today (0 games), so it shows your side only until the refresh downloads challenger games.
- **Debrief.** `debrief` is the debrief text (or null); its other fields are in `debrief_meta`.

**Checks**
- 14 API tests run in Docker against synthetic fixtures:
  `docker run --rm --network none tft-coach-api python -m unittest discover -s tests -t .`
  - Fixtures: a fake `tft.db` with three Set 19 traits, MetaTFT-shaped games, Set 18 games with no
    label, a challengers store, a debrief.
  - Covered: every route, the 400/404 cases, set derivation, trait learning and emblem case, and
    rebuild on change.
- Real run: `python -m tests.real_run 19`, with the three mounts and `--network none`, prints the set
  counts, the top 5 comps and the inferred-vs-Riot comparison.
- `docker compose up -d api`: all routes answered 200 on real data on 127.0.0.1:8765, and
  `?set=xyz` returned 400. Then `docker compose down`.
