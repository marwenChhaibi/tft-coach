# Frontend: Best starters show the backend's `starters`

**What**

- The Best starters tab now leads with **Start around one unit**: the backend's new `starters` list (2-1 boards grouped by their strongest unit). Each card names the lead unit, and every partner unit shows the share of those boards it stood next to it on. The exact three-unit `openers` follow under **Exact openers**.
- `normalizeMeta` maps `starters` with the same opener mapping, and the sample mock includes starters.

**Why**

The backend (31abafd) added `starters` because exact 3-unit openers are rare on real data. Set 19 has 1 opener against 8 starters, since boards exist for only 116 of 197 games. Without starters the tab would show a single card.

**Checks**

- Docker typecheck and vitest 49/49. The new test covers the starters section, its order and a partner's share.
- Real data in the built-in browser on desktop and mobile: 8 starters, then 1 opener, with "you" pills on the starters he has played.
- web was rebuilt with `--no-deps`, so the api was not restarted.
