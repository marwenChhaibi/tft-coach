# One page to read before a game (roadmap step 17)

**What.** Improve now shows one page: the pre-game page, built from its text file. Nothing on it is typed into the app.

- `scripts/refresh.vbs` copies the text from the reports folder to `data/pregame.md` (ignored by git) every 30 minutes.
- `backend/app/pregame.py` reads the copy and serves it at `/api/pregame`, only to this PC. Without the file the app says the
  page is not here.
- Each line keeps its label and source. A table without a label of its own is marked as such.
- On top, a box says how augments, positioning and encounters are handled, in the page's own words. If the page is silent
  on one of them, the box says that.
- A warning appears when the page was written for another patch, or when the patch in play is not sure.
- Home keeps one habit system (the two habits) and a link to the page.
- Behind the link "Old pages, untested, replaced 28 Dec": the strategy of 24 December, "Work on this", "Try next", the plan,
  levels and gold, all habits, you against challengers, the quiz and the lobby advice. Old addresses still open them.
- "Your lobbies" keeps its counts. The open and crowded lists, the map and the rule moved to the old pages.

**Why.** The app gave advice in several places, some of it untested, and the pieces could disagree. Now there is one page
where every line says what it rests on.

**Not done.** The page is only as sure as its labels: most lines are opinion or arithmetic, and nothing on it has been tested
in games. A single game's page still gives its own remarks.
