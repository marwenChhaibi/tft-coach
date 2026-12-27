# The last real match IDs and game times are out (27 Dec 2026)

**What**
- `docs/changes/2026-12-21-frontend-lobby-real-data.md` and `tests/test_metatft.py` now use made-up match IDs. They are
  the same made-up numbers as in the web app's sample. The test still checks that the game's number becomes its match ID.
- The web app's sample: all 97 end times moved by one made-up shift, so order and gaps are the same. The game times in
  the `moments.json` titles, the plan's end time and the rank time moved with them. The weekly labels in `habits.json`
  moved by one week.
- `frontend/API-NEEDS.md`: the two example times came from a real game; they use the moved time now.
- Added: `tests/test_no_real_ids.py`. It reads every text file of the project (docs, backend, frontend, lab, tests) and fails
  on a real-looking match, recorder or player ID. It gives the file and line, never the ID.
- The README's test command now mounts the repo. Without that the new test sees only `tftcoach/` and `tests/`, and says
  so with a skip.

**Why:** the repo is public. A match ID or an exact game time helps anyone find the game and everyone who played it.

**Patches:** no test and no page works out a patch from the sample's times, so the shift was free to choose. By date,
some sample games now fall in another patch than the real ones did.

**Known:** two of the 97 games now fall in the week next to the one they are counted in. Nothing compares the two.
Places, comps and the gaps between games are still real. Git history still holds the old IDs and times. The running web
container keeps the old sample until its next rebuild.
