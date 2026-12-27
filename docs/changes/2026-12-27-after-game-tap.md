# After a game: tap the encounter and the augments (27 Dec 2026)

**What**
- Home has a card "After the game" for each finished ranked game since the two-habits start: the augments taken at 2-1, 3-2
  and 4-2 (type a few letters, pick the name) and the opening encounter (one tap, 25 names). Every field can stay empty, Skip
  closes it, and an answer can be changed later. Names only: no win rate, no grade, no advice.
- `GET /api/after-game` and `PUT /api/after-game/{match_id}`. Only finished ranked games and listed names are accepted.
- The answers are in `data/after-game/answers.json`: git-ignored, on this PC only. That folder is the only place the API can
  write; the recorders' files and the rest of `data/` stay read-only. Through the optional public link the route answers 404.
- Not during a game: `scripts/refresh.vbs` (every 5 minutes) now leaves the empty file `data/in-game` when a game runs, and
  the card stays away while that sign is fresh. A page left open looks again every minute.

**Why:** no recording and no Riot answer holds the augments or the encounter for Set 19, so later comparisons cannot take
them into account unless they are noted by hand.

**Limits**
- The card can stay up to about 6 minutes into a new game, until the next scheduled look.
- The sign has not been seen in a real game yet, only in tests, and no real answer has been saved yet.
- Augment names are Data Dragon's current list (343); a new patch's names arrive with the next icon download.
