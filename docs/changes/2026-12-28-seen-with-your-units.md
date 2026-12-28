# Rivals are "seen with your units", and the app can say if a game is open

**What was seen.** The lobby and game pages said "contested you", and "No one else" when no rival was marked. They count
from the rival boards that were met, and those can miss units or a whole player. So a missing board looked like a free
carry. Now:
- the mark is "seen with your units"; the groups are "None seen", "1 other seen", "2+ others seen";
- a player without any unit reads "board not seen";
- each page says once that boards can be incomplete;
- the rule's text says "when none was seen with it"; the word "uncontested" is gone from every text.

The counting is unchanged. The API's field names are too, and API-NEEDS.md says that 0 means none seen.

**A game is open.** `GET /api/card/game-open` answers `{"game_open": "yes" | "no" | "unknown"}`, for the card. The API runs
in a container and cannot see Windows programs, and the refresh task only looks every 5 minutes, or later while it works. So
`refresh.vbs` now starts `scripts/game-look.vbs`: hidden, one at a time, it asks Windows the download gate's question every
10 seconds and writes the answer to `data/game-look`. It looks at nothing else. A failed look, a file older than 30 seconds
or no file is "unknown", never "no". It ends when the file is deleted (the uninstaller does that) or after 12 hours; until
the next tick of the task the answer is then "unknown".
