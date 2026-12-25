# Collect tactics.tools' comps

**What:** the auto-refresh now also downloads tactics.tools' comp statistics for four rank groups: Master+, Diamond+,
Emerald+ and Platinum+. No screen uses them yet.
- Each file is asked at most every 12 hours, one at a time with a pause. A failed download keeps the old file. A 403 or
  429 stops the whole run.
- They go into `collect.db` as their own dataset (source `tactics.tools`, dataset `comps`), and every kind of row starts with
  `tt_`, so no query can mix them with MetaTFT's comps by accident.
- Kept per comp: places, top 4 and wins, with and without an emblem, the played boards, items, item pairs and item counts
  per champion, star levels, and the trend by day and by region.
- Player names (`topPlayers`) and the empty augment lists are dropped before anything is written, the saved copy included.
- The research note that said no separate comp file was known is corrected.

**Why:** a second source for comps, with items and trends per comp, to show beside MetaTFT's numbers and never averaged
with them.

**Checked:**
- Tests, in Docker without network: rows, names dropped, exact repeats counted once, stop on 429, one bad file.
- One real download on 25 December: 30 to 36 comps per rank from 45,159 (Master+), 294,915 (Diamond+), 812,461 (Emerald+)
  and 2,256,828 (Platinum+) boards.
- Against the site's Diamond+ page, same address with the patch id: K/DA Draven & Kai'Sa 4.16, 55.3% top 4, 17.9% wins,
  and Vayne & Zac 4.31, 55.6%, 9.25%. Both match to the last digit shown.

**Limits:**
- `latest` is the last three days. The site's page shows the whole patch, so its numbers differ a little from ours
  (Draven & Kai'Sa, Diamond+: 4.19 here, 4.16 there).
- 30% of the Diamond+ boards belong to no listed comp.
- The groups are tactics.tools' own. A group can appear at one rank and not at another.
- The database grows by about 6 MB per download of all four files, so up to 12 MB a day.
