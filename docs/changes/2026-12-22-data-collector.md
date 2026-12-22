# One database with every source

**What:** `python -m tftcoach collect` puts every source we may use into `data/collect/collect.db` (SQLite), ready
for analysis. The auto-refresh runs it; each source is asked at most every 12 hours.

| Source | What we keep |
|---|---|
| MetaTFT, by rank | units, items per unit, items and traits, for each of the 10 ranks and for all, last 3 days |
| MetaTFT comps | comps, item sets, boards by level, comps by rank; by day, final level and star level from the next stats download on |
| tactics.tools | units, items and traits for Platinum+ to Grandmaster+, last 2 days |
| TFT Academy | the hand-made comp list: tier, boards, items, openers, carousel |
| Riot API | whole games: the ones the sync already has, plus a small sample of Platinum to Master games from EUW, NA and Korea (`collect --riot`) |
| MetaTFT recordings | the round-by-round recordings the challengers job already has, without player names |

**Why:** the numbers were spread over files with different shapes, and only top-player games were stored raw.

## Never count the same games twice

- A Riot game is stored once, by its match id, whichever job brings it.
- MetaTFT and tactics.tools count the same Riot games. **Never add their numbers together.** Use the view `best`: one
  row per number, from the site with the larger sample. The other site is only a cross-check.
- Every download covers the last few days, so two downloads overlap. The views show the newest only. An answer that
  did not change is not stored again.
- `DIAMOND` is that rank alone, `DIAMOND+` is that rank and up, `ALL` is everybody. They overlap: pick one.
- Recordings have no Riot match id. Pairing them with Riot games by time, finish and board gave only chance hits, so
  they stay in their own table. Never add them to the Riot games.
- MetaTFT's comps by rank cover more days than its comps for all ranks. Compare comps within one rank only.

## How to read it

`collect --report` prints what is in it, how old it is, and how far the two sites disagree. Tables and views:

- `best`, `latest`: `source, rank, kind, key, detail, n, avg, top4, win`. `kind` is `unit`, `unit_items` (detail = number
  of items), `item`, `trait`, `comp`, `comp_day`, `comp_level`, `comp_unit_stars`, `build`, `held_board`, `final_board`; from our own Riot
  games also `level`, `unit_stars` and `trait_count`.
- `matches`, `boards`, `board_units` (one row per unit on a board, with stars and items), `players` (rank only).
- `comps` (what each comp id is), `recordings`, `snapshots` (where each number came from; `raw` is MetaTFT's answer).

```sql
-- best units in Emerald and up
SELECT key, source, n, avg, top4 FROM best WHERE kind='unit' AND rank='EMERALD+' AND n>20000 ORDER BY avg LIMIT 10;
-- how one unit does at each rank
SELECT rank, n, avg FROM latest WHERE source='metatft' AND kind='unit' AND key='DA_Jinx19';
-- our own games: average place with a 3-star unit
SELECT unit, COUNT(*) n, AVG(placement) FROM board_units WHERE stars=3 GROUP BY unit HAVING n>50 ORDER BY 3;
```

A low average is not proof that a unit makes you win: expensive units sit on boards that were already winning.

## Left out

- Augment statistics (Riot forbids showing them), player names, anything about a game in progress.
- OP.GG (its terms ban automated collection), MetaBot's API and MetaSrc (they refuse robots), LoLCHESS (bot check),
  PivotTFT (terms, and a smaller sample), SeeMeta (no numbers in its pages).
- The statistics belong to the sites. The database stays in `data/`, outside git: do not publish it.

**Changed too:** `tactics.py` also keeps traits and win rates; `jobs.global_stats` also saves the parts of its answers
it used to drop (`data/global/details.json`, no extra requests); `riot.py` can read the ladder below Master.

**Checked:** on real data, 22 December 2026.
- 1,755 Riot games stored, 1,755 different (Europe West 1,461, Korea 161, North America 133), and no number appears
  twice in `best`. A second run right after asked no site again.
- MetaTFT's ten ranks add up to 99.5% of its all-ranks total (20.0 of 20.1 million boards).
- MetaTFT and tactics.tools agree on average place: 0.01 to 0.03 apart per rank, 0.24 at most (a rare radiant item).
- The first run with the Riot key brought 456 games. It found no Diamond players in North America: the random ladder page
  came back empty. It now falls back to the first page, then to division IV. That fix is tested, not yet run for real.
- A saved MetaTFT answer gives the same totals by day, level and star level as the site's own. The full download of
  those comes with the next stats refresh (at most 12 hours).
- Tests: 239 pass.

**Known:** 17 of the 1,755 games are stored with fewer than 8 boards. We did not look into why.
