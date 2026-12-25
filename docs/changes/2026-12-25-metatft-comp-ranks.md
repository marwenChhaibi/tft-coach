# MetaTFT's comp numbers show the ranks they really cover

**What was wrong.** We stored and showed MetaTFT's comp totals as "all ranks". They are not. MetaTFT does not name the
ranks, and it changed them: Emerald and up until 24 December, Diamond and up in the download of 25 December. So the average
places on the Meta comps page moved that day partly because other players were counted, not because the comps changed.

**How we know.** The total of all comps equals the sum of the single ranks from Emerald up (later Diamond up) within 0.02%.
This also shows that the numbers by rank cover the same days as the totals. Our texts said "more days", which was wrong.

**What changed**
- `collect.rank_span` works the ranks out for each download. No match within 0.1% gives "UNKNOWN", never a guess.
- `collect.db`: the datasets `comps` and `comp_details` carry that label. The old rows are relabelled once, when the
  database is next opened (views version 3). The "latest" views keep only the newest download of these two, whatever its ranks.
- `/api/global` has a new field `scope`, for example `{"id": "DIAMOND+", "label": "Diamond and up"}`, or null.
- The Meta comps page shows that label where it said "All ranks", and no longer speaks of more days.
- Improve: the "Wider ladder" hint said all ranks; tactics.tools' number there is Diamond and up.

**Not changed.** Units, items and traits by rank: their "all ranks" files really are all ranks.

**Not proven.** Item sets and boards come from separate files without counts by rank. They get the label of the comp totals
from the same download; that is likely, not checked.

**Careful.** Do not compare MetaTFT comp totals from before and after 25 December. Use the numbers by rank for that.

**Checked.** Core, API and web tests in Docker. The relabelling ran on a copy of the real database: five older downloads
became Emerald+, the newest Diamond+, in 8 seconds, and the integrity check passed.
