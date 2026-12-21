# Frontend: icons, Items screen, Profile landing page

**What**

- Icons everywhere. Each unit shows a portrait with a border in its cost colour and its stars. Items show as icons under each unit on game boards. Traits get hexagons in their tier colour, and augments get their own icons. They are used in the game page, the games list, Units, Comps and traits, Overview, Profile and the Plan comp cards. When the API gives no icon, or the picture fails to load, a two-letter badge takes its place, so a broken image never shows.
- **Items** screen (`/items`): average place with each item on the final board, with tabs for finished items and components, a minimum games filter, and how often each item sat on your carry.
- **Profile** is the new landing page (`/`). It shows your Riot id, plus your rank with LP and W/L and when it was read. If the rank never synced, it says so and gives the rank job's error. If the last check failed, it warns that the rank may be out of date. It then shows the headline tiles, "Your top advice" cards with the cost in places and where each came from, and "What works" / "What costs you" comps and units with icons. Overview moved to `/overview`.
- Reads the API's Round 2 shapes, and still accepts the older ones:
  - board units: `item_list` refs, else `items` as names or refs;
  - game augments: `augment_list`, else `augments`;
  - the final board: `board`, else the last round's board;
  - profile: `riot_id` may be null, plus `rank_checked_at`, `rank_error` and `rank_stale`;
  - `carry_icon` on games, comps and plan comps.
- The mocks follow the same shapes: item and augment refs, board unit cost, `/api/items` and `/api/profile`.

**Why**

Marwen asked why there were no icons, items, augments, profile stats or best advice. The API now serves icons and those endpoints. The landing page leads with what matters most: where he stands, and the few habits that cost him the most places.

**Checked**

- Typecheck, plus 37 tests in Docker. The new tests cover the icon fallback (no icon, and an image error), Items, a Profile with no rank and with a stale rank, `item_list` and `augment_list`, and that best and worst picks do not overlap.
- Real data via `docker compose up -d --build`, run against the backend's Round 2 code in the working tree, which was not committed yet. I checked Profile, Items, Units, Comps and traits, and a game board in light and dark, desktop and mobile; all real icons loaded. Then `docker compose down`.
