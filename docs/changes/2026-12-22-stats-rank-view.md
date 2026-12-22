# Stats: comps by rank

**What:** the Comps tab of Stats has a rank picker. It opens on your own rank (from the last rank download) and
sorts the comps by their average place there, with the share and number of boards beside it. "Less played, still
strong" follows the chosen rank. A comp's card has a small table of its results at every rank. "All ranks" shows
the old numbers, and is what an unranked player gets.

**Why:** a comp that wins for everybody does not always win at your rank, and the other way round.

**How:** the per-rank rows were already in the MetaTFT answers the stats job downloads, so there are no extra
requests. Iron and Bronze share an entry, and so do Master, Grandmaster and Challenger. Under 1,000 boards at a
rank, the average is not shown and the comp goes last.

**Know this:** MetaTFT counts more days by rank than in its all ranks numbers (often several times more boards),
and does not say how many. So comps are compared only with other comps at the same rank, and the page says so.

**Checked:** backend 60 tests, frontend 71 tests, both in Docker. A real download: 68 comps, all with rank rows.
Opened in the browser at desktop and phone width.

**Not changed:** the other three tabs, the best boards by level included, are still for all ranks.
