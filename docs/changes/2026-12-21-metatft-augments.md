# MetaTFT augments on the round pages (21 Dec 2026)

## What

- `metatft.py` fills each round's `augment_pick`, `augment_offers` and a new
  `augment_rerolled` from two per-round fields:
  - `overwolf_augments.picked_augment`: the picks so far, by slot. A pick is the
    slot that fills in that round.
  - `overwolf_augment_history`: every offer set shown at that choice. Each reroll
    adds a set that differs by one augment. The final offer is the last set that
    holds the pick; anything seen earlier and not in it was rerolled away.
- The game's `augments` fall back to the picked list when the end-of-game
  `localPlayer.augments` is empty, which it always is in these files.
- The report's Augments section adds "rerolled away: ...".
- `patchdata.Names` resolves MetaTFT ids (`DA_InvestedPlus`) through the cached
  CommunityDragon augment names (`TFT_Augment_InvestedPlus` = "Invested+").
  `prettify` turns trailing `Plus` into `+` and drops a trailing `Augment`.
- Tests: 5 new (59 total, all pass in Docker).

## Why

The pages from MetaTFT games showed no augments, so a bad pick or a wasted reroll
was invisible.

## Limit

MetaTFT stored no augment data for Set 19 games (all of December, 46 ranked):
those fields are empty in every one of them. Set 18 games (40 ranked, Sep to Nov)
all have it. In total, 48 pages now show augments: those 40 plus the 8
TFTAcademy games.
