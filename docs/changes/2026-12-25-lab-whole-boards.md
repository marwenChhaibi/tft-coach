# Lab: which recorded boards are whole

**What:** each recorded round now has `seen`: how many units MetaTFT's damage list names on your side and on the
opponent's. `fights.boards(round)` compares that with the two recorded boards and says one of four things: `complete`,
`short`, `no tracker` (no list, or the list of the round before left standing) or `not read` (an older row whose file is
gone). Summons and effects that are never on a board do not count (`costs.NOT_UNITS`). Only the two counts are kept, no
damage numbers. The job `tftlab.fights mark` adds `seen` to the rows stored before today; new downloads get it by
themselves.

**Why:** about half of the recorded fights miss at least one unit, nearly always the opponent's. Stage 1 learned from
those as if they were whole. Version 2 of the fight explainer needs to know which boards it can trust.

**Checked:** on a copy first, then on the stored rows. 119 of 119 own games and 1,217 of 1,308 challenger games are marked.
A separate comparison with the old files found no other difference, not even in the order of the fields. The old files are
in `data/lab/before-seen-2026-12-25/`. Of the 21,477 fights open to the lab: 8,722 complete, 10,451 short, 907 without a
tracker, 1,397 not read. Twelve faults were planted in the code, and the tests caught all twelve.

**Limits:** 91 challenger games have no saved file, so their fights stay `not read`. A unit name nobody knows yet counts as a
unit, so such a board reads as short, never wrongly as complete. The recording player won only 29% of the fights without a
tracker: that state tells the result, so no model may use it.
