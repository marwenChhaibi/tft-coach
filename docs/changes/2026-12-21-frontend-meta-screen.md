# Frontend: Meta screen (best starters, comps, item lookup) and Profile "Try next"

**What**

- New **Meta** screen (`/meta`, in the nav after Profile) on the backend's `GET /api/meta?set=`, with three tabs (kept in the URL, `?tab=`):
  - **Comps to play**: one card per comp, sorted by average place, filterable to All / You play / New to you. Each card has the carry portrait (cost border, stars), the trait chips, strong players vs your own result (with the place difference), the core units, "Build on <carry>" item sets with avg place, the Diamond+ most-built row, other items, a **level timeline** (level 7/8/9 and the roll-down on a 2-1…5-1+ stage axis, with rare levels drawn hollow and their reach share said underneath), and the guide lines.
  - **Best starters**: opener cards (three 2-1 units with stars and items, avg place, top 4, games, first items and win-streak rate), with a "you: N games, avg" pill on the openers he has played.
  - **Item lookup**: search and pick an item, see its own numbers (strong players, Diamond+, first-item rate) and a table of who holds it best (the Top 4 column hides when the source has none).
- **Profile** gets a "Try next" card: the best comp (by avg place) he has played fewer than 3 times, linking to that comp's card on the Meta screen (`?comp=<key>` focuses and scrolls to it).
- `api/meta.ts` `normalizeMeta()` maps the backend JSON onto the frontend types: the carry is an id and takes its cost and stars from its `core_units` entry (then left out of the core row); `level_timing` `lvl7…` and `reached` become `{7,8,9}` plus `level_reached`; flat comp/item stats; `best_holders` become holders; `common_carousel_or_first_items` becomes first items; `source` becomes the source name. Rates over 1 are read as percents (tactics.tools Diamond+ `top4_rate` arrives as 57.48).
- The sample mock `meta()` now returns the backend's exact JSON, so sample mode goes through the same normalizer.

**Why**

Round 3 of the companion: before a game he wants to know which starters and comps the strong players win with, what to build on the carry and when to level, next to how he does with them himself.

**Checks**

- Docker typecheck and vitest: 48/48 (new `meta.test.tsx`: mock shape, backend field mapping, stage axis, Try next pick, nav order, sorting and filters, timeline label and same-round levels, item lookup, Profile → focused comp card).
- Real data (set 19, api 31abafd), in the built-in browser, desktop and mobile, light and dark: 15 comps, 1 opener, 56 items; Try next → Kaisa → focused card. Found and fixed on real data: levels 8 and 9 on the same round hid each other (now one marker), and Diamond+ top 4 showed as 5748%.
