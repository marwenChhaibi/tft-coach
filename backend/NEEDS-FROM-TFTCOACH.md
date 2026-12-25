# What the backend needs from `tftcoach/`

The backend imports `tftcoach` and never edits it. These are the changes there that would let it drop
its own workarounds. Each one says what the backend does today.

1. **Champion → traits table in `patchdata`.** Neither recorder writes traits and `names.json` keeps
   names only. Today `backend/app/traits.py` learns each trait's members and breakpoints from the
   5.7k Riot boards in `tft.db`. On Set 19 it gets every trait on 54% of boards and the comp's top-2
   traits on 86%. KDA (Riot counts up to 13 units), Frontman and Juggernaut are the weak ones.
   **Set 18 games get no traits at all, because `tft.db` holds no Set 18 boards.** A cached table of
   champion traits and breakpoints from Community Dragon, written by `patchdata` during refresh, would
   give exact traits for every set, and `traits.py` could go.
2. **`metatft.to_timeline` should keep the end-of-game board**, meaning `end_game.localPlayer.boardPieces`
   with star level, items and price. Today `backend/app/loader.py` copies `metatft.load` only to add
   `final_board`. The price is also where unit costs come from.
3. **A read-only way to open `tft.db`.** `DB.__init__` makes folders and runs the schema, which writes.
   Today the backend copies `tft.db` to a temp folder and builds the object with `DB.__new__`.
4. **`names.json` lacks most `DA_*19` names.** `prettify` fills them in (`DA_KSante19` → "KSante",
   `DA_DrMundo19` → "Dr Mundo"). Apostrophes and spaces in names such as K'Sante come out wrong until
   the patch cache has Set 19.
5. **Set 19 has augments, but our data does not hold them.** The patch 19.1 and 19.2 notes change dozens
   of them. Riot's match data omits them (0 of 5,737 boards carries one) and no recorder pick is stored, so
   `/api/augments?set=19` is `[]`. An empty list means "not recorded", never "none in the game".
6. **`challengers.compact` should keep each round's board** (units, stars, items) and the game file's
   URL. Today `backend/jobs/challenger_boards.py` fetches every challenger game file a second time to get
   the boards the meta page needs (openers at 2-1, final boards, first finished item). With boards in
   `games.json`, that job and its extra MetaTFT requests can go.
