# L4: games from MetaTFT's local store

**What**
- `tftcoach/metatft.py`: reads MetaTFT's IndexedDB blob files (snappy + Blink
  envelope + V8 structured clone, stdlib only) and turns each game into the same
  timeline `academy.replay` makes. Dedupes games saved twice; ranked only by default.
- `rounds` command (old `academy` name kept as an alias) loads TFTAcademy and
  MetaTFT, whichever is mounted, read-only.
- Report: source named on each page; "gold at the fight" column for MetaTFT games
  (no start-of-round gold there); rerolls note per source; across-games block moved
  to the top of the index; idle-components average only over games that record the
  item bench.
- Names: overlay ids like `DA_Sett19` show as "Sett".
- 13 new tests (54 total).

**Why**
TFTAcademy stopped recording on 4 Sep 2026, so the reports ended there. MetaTFT
recorded all 406 games since (86 ranked); the index now runs to 21 Dec.
