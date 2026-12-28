# World of Warcraft and Hearts of Iron also count as a game for the downloads

**What.** `scripts/daily.vbs`, `scripts/refresh.vbs` and `scripts/game-look.vbs` now look for every game that
`scripts/idle.ps1` knows by name: League of Legends, Teamfight Tactics, World of Warcraft (Wow, WowT, WowB, WowClassic) and hoi4.
Before, they looked only for League of Legends and Teamfight Tactics. A test keeps the four scripts the same.

**Why.** Nothing may run or download while a game is open, whichever game it is. The rank download reads the answer of
`game-look.vbs`, so it stops for these games too.

**What else changes.** While one of these games is open, the refresh every 5 minutes does nothing, and the web app and
the card say that a game is open.

**Not covered.** `idle.ps1` also finds unknown games by their folder (Steam, Xbox, Epic) or a full-screen window. These
three scripts do not.

Also: small wording changes in three older notes.
