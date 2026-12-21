# tactics.tools grades on your final board

**What**
- New `stats` command (`tftcoach/tactics.py`). It downloads tactics.tools' unit and item stats for
  ranked games at Diamond+ over the last two days. Today that is 94 units and 133 items from
  586k boards.
  - Use `--rank master|gm|emerald|platinum` for another rank.
  - It downloads at most every 12 hours and caches the stats in `data/tactics/`.
  - If the download fails, the cached stats are kept.
- Each game page has a new section, "Your final board against Diamond+", that shows:
  - every unit's average place;
  - its items, with the ones among that unit's five most built in bold;
  - the most-built items for your item holders.
- The index has a new line: the share of items on your item holders that are on that unit's
  most-built list, in top-4 games against the others. Today it is 33% in 30 top-4 games against
  31% in 17 others, so item choice is not where your places go.
- 47 games are graded: the Set 19 ones. Set 18 boards use other unit ids, so they are left out
  rather than graded against the wrong set.
- Set 19 has no augments, so tactics.tools shows no augment stats and the pages grade units and
  items only.

**How**
- The source is one public JSON file, `d3.tft.tools/stats2/general/1100/latest/<rank>`, the
  same one the site loads. It needs no key. robots.txt allows it and the terms have no
  scraping clause. Every 12 hours that is about 120 kB a day.
- tactics.tools and MetaTFT use the same ids (`DA_Jinx19`), so no mapping is needed.
- Only the `stats` container has network access. `rounds` stays `--network none` and reads the
  cache.
- The auto-refresh launcher runs `stats` first. The stats file is part of the refresh
  fingerprint, so new stats rebuild the pages.

**Tests**: 91 pass in Docker (5 new in `tests/test_tactics.py`). A real run fetched the stats.
The launcher run twice: the first run rebuilt the pages, and the second printed "no new games
since the last run". No containers were left behind.
