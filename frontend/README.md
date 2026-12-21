# TFT coach frontend

React + Vite + TypeScript app on top of the coach JSON API (`backend/`, 127.0.0.1:8765).
Before or after a game only: nothing here runs while you play.

## Run

```
docker build -t tft-coach-frontend frontend
docker run --rm -d --name tft-frontend -p 127.0.0.1:8780:80 --add-host=host.docker.internal:host-gateway tft-coach-frontend
```

Open http://127.0.0.1:8780. nginx serves the app and sends `/api` to the backend
(`-e BACKEND_URL=...` to point elsewhere). Stop with `docker stop tft-frontend`.

When the API is down, or with `?mock=1`, the app shows bundled sample data and says so in a
banner. The sample uses the real games and places; boards, rounds and challenger stats are made up.

## Develop and test (all in Docker)

```
docker run --rm -v "$PWD/frontend:/app" -w /app node:22-alpine npm ci
docker run --rm -v "$PWD/frontend:/app" -w /app node:22-alpine npm run typecheck
docker run --rm -v "$PWD/frontend:/app" -w /app node:22-alpine npm test
```

The image build runs the tests too, so a failing test fails the build.

## Screens

The set picker in the header filters every screen (`?set=19|18|all`; the newest set by default). Plan and Quiz cover all your games and say so: `/api/plan` and `/api/quiz` take no set.

1. **Overview**: average place, top 4, wins; games per place; average place by day; recent games; best comps.
2. **Games** and **game page**: filters by result and carry; the game page has health, level, gold and rerolls round by round, what cost the most, the debrief and the final board.
3. **Units**: average place with each unit, by cost.
4. **Comps, traits, augments**: average place and how the games ended, plus a full table.
5. **You vs challengers**: the biggest gaps, you vs challenger top 4 on level, gold, rerolls, 2-stars and health, when the big roll-down happens, and the same per carry.
6. **Plan & practice**: three habits for the next game, level pace, keep/drop per comp, what wins now; a quiz from your own games; your habits week by week.

Every chart has a table view and hover details. Light and dark follow the system unless you pick one.

## Layout

- `src/api/`: types and client (mock fallback)
- `src/charts/`: the SVG charts, no chart library
- `src/components/ui.tsx`: cards, tables, tabs, states
- `src/pages/`: one file per screen
- `src/mocks/`: sample data, shaped exactly like the API
- `API-NEEDS.md`: open points with the backend
