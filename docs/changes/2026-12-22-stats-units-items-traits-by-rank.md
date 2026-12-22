# Stats tab: units, items and traits at your rank

**What:** a new tab, "Units, items, traits", on the Stats page. It lists every champion, item and trait step with its
average place, top 4, first places and how often it is played, at your rank, any other rank or all ranks. Champions
can be filtered by cost and items by kind (normal, emblem, artifact, radiant, tactician). The rank choice is the same
one as in the Comps tab. The API has it as `GET /api/global/ranks`, read from the collector's database
(`data/collect/collect.db`); nothing new is downloaded.

**Why:** only comps were split by rank, while the collector already had units, items and traits for every rank.

**How to read it:** a low average place is not proof that something wins games. Expensive champions, rare items and
high trait steps are mostly on boards that were already doing well, so the page says to compare champions of the same
cost, items of the same kind and traits that need as many champions.

- Results under 1,000 boards are hidden ("Too few boards"), as in the Comps tab.
- MetaTFT counts a different number of boards for units, items and traits; each table shows its own.
- Items show how many times they were held, not a share of boards: one board can hold several copies.
- A trait shows how many champions it needs only when that is certain, else "step 2 of 7".
- Components, the game's placeholder, items that a trait or champion makes for itself and one-champion traits are left out.

**Checked:** backend 67 tests and frontend 73 tests in Docker. On the real data: 94 units, 132 items, 92 trait steps
at 7 ranks, all with an icon and every champion with a cost. Looked at in the browser, light and dark, wide and phone width.

**Not changed:** the other Stats tabs, the collector and what it downloads. Augment win rates stay out (Riot's rules).
