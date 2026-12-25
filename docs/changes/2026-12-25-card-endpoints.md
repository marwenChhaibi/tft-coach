# The card's plan and last game

`GET /api/card/plan` and `GET /api/card/last-game` (contract: tft-card/docs/API.md) returned 404. They now answer.

**Every answer is `learning` and holds no advice.** No rule has been tested on games yet, so `do`, `gap_places`,
`range`, `board_score` and `moments` stay empty. The rules waiting for their test are not computed or hinted at here.

- Plan: what was usual in the player's own top-4 games of this patch period at 2-1, 3-2, 3-5 and 4-2 (level, gold left,
  HP), with the number of games. A line needs 5 games. These are descriptions of games that went well, not a reason
  why they did.
- Focus habit `levels-on-time`: level 6 at 3-2 and level 7 by 3-7. A missed level is
  excused, and the game not counted, in a low-level roll plan or when the gold for it was never there. The count in the plan notes
  (35 of 54) leaves out only the roll plans, so the two numbers differ.
- Last game: health, level, gold, board cost, place by health, and MetaTFT's own win chance for each round.
- `off`, with the reason, when the patch of the games is not sure: around a patch change, in another set, and from the
  next patch (about 6 January 2027) until its line is entered. `backend/app/periods.py` repeats the table of
  `lab/tftlab/patches.py`, which is not in the image; a test fails when they differ. Change both.

**MetaTFT's win chance is new in the timeline (`win_chance`).** MetaTFT leaves the last fight's number in place in rounds
it did not judge: all 283 numbers in monster rounds and 52 in player fights were repeats. Repeats are dropped, not shown.

**Board cost** leaves out pieces that are never bought (Pyke's idol, Void Spawn, Ocean Song's instruments) and prices
Seraphine's two forms as the 2-cost she is. Without this 300 of 2,090 boards had no cost. The tempo page does not
know the two forms yet.
