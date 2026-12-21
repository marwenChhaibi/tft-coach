# Frontend app on the coach API

**What**
- New `frontend/`: a React + Vite + TypeScript app served by nginx in Docker on 127.0.0.1:8780.
  It replaces reading the static HTML reports with one app with six screens:
  overview, games and game page, units, comps/traits/augments, you vs challengers, and
  plan/quiz/habits.
- A set picker filters every screen (Set 19 by default, then Set 18, no set, all sets).
- Charts are hand-built SVG: games per place, average place by day, round-by-round health,
  level, gold and rerolls, dot plots of average place, stacked result bars, you vs challenger
  small multiples, roll-down timing bars and weekly habit trends. Each has a table view and
  hover details. Light and dark themes, desktop and phone layouts.
- When the API is not running the app uses bundled sample data and says so in a banner.
- `frontend/API-NEEDS.md` lists 9 open points with the backend; the UI copes with each today.

**Why**
- The static pages show one view at a time and cannot filter by set. An app on the JSON API can,
  and it gives the challenger and habit data proper charts.
- Still before or after a game only: no overlay, nothing that runs during play.

**How**
- nginx proxies `/api` to `host.docker.internal:8765` (the `backend/` session's API).
- No chart library: small SVG components with one shared scale helper, colors from fixed
  categorical and status palettes.
- Everything builds and tests in `node:22-alpine` with `--rm`; nothing opens a window.

**Tests**: 26 pass in a node container (scales, formatters, mock data against the contract,
and app tests for every screen, the set picker, table sorting and the quiz). The image build runs
them. Every screen was checked in the built-in browser in light and dark, at desktop and phone
width, on the sample data (the backend was not running).
