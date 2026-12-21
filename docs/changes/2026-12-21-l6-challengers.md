# L6: you vs challengers, round by round

**What.** `data/reports/challengers.html` sets your rounds next to those of top-ladder players, linked
from the index and the plan page.

- **Where the games come from.** `tft-coach challengers` reads MetaTFT's public top-300 ladder. For each player
  it reads their profile and downloads, at most 15 per player, the games they recorded with the MetaTFT app in
  the last 14 days. These are the same round-by-round recordings the app makes of your own games: level, gold,
  HP, rolls and board at every round.
  - Only ranked games are kept, and only games with at least 10 recorded rounds.
  - Each game is shrunk to what the page needs (about 1 KB), in `data/challengers/games.json`. Games older
    than 14 days drop out.
- **What the page shows.**
  - The top-4 finishes of the current set only (the set of the newest downloaded game), next to your own
    games of the same set from the same weeks.
  - **On your own comps:** for each carry you played 3+ times, the same gaps and a key-round table against
    challenger top-4 games on the same carry. The carry is the unit holding the most items on the last board
    (ties go to more stars). Carries with fewer than 10 challenger games are listed as "not enough yet".
  - **All comps together, biggest gaps:** at the key rounds (2-1 to 6-1), the largest differences in level,
    rolls so far, gold and 2-star units, each with a floor so small noise is not shown.
  - **Round by round:** a table of level, gold, rolls so far, 2-stars and HP, yours next to theirs.
  - **When the big roll happens:** the round of the biggest roll-down in each game (5+ rolls) and the level
    at that moment, for them and for you.
- **When it runs.** The download runs with the auto-refresh, in its own hidden container that has network
  and sees only the data folder. It downloads at most every 12 hours and at most 200 games per run. A first
  download takes a few runs. The page itself is built offline with the other pages.

**Why.** The plan page says what challengers play. This says when they do it: when they level, when they
roll, how much gold they keep. Your own rounds are then set against those numbers.

**Choices made.**
- **Polite to MetaTFT.** There is one request every 2 seconds. After a short "too many requests" (2 minutes
  or less) it waits as told, or 60 s, and tries 3 times. A longer ban, or a fourth refusal, ends the run: what
  it has is kept, and the next try comes when the site allows, 1 hour at least. MetaTFT's Cloudflare asked for
  50 minutes (`Retry-After: 2981`) after the early hurried runs. The first version slept through that inside the
  container, up to 3 times.
- **One run at a time.** A run marks itself as running, so a second auto-refresh tick 5 minutes later skips
  instead of downloading the same games. A mark older than 2 hours is ignored, so a run that died does not
  block the next ones.
- A game that fails to download is retried next run. A game that is not ranked or has too few rounds is
  never fetched again.
- Your games of another set are left out, and so are games from more than 30 days before their oldest game.
  This keeps the comparison on the same patch era.
- A gap needs at least 3 of your games and 15 of theirs at that round (10 of theirs on a single carry).
- **Same comp before all comps.** A reroll game stays low on purpose and a fast-8 game levels early, so the
  all-comps average can call a good reroll game "behind on levels". The per-carry section comes first on the
  page for that reason. Of your 49 Set 19 games all have a carry found; 5 carries have 3+ games (Jinx 6,
  Xayah, Mel, Aphelios and Ahri 3 each).

**Checked.**
- 143 tests pass in Docker (20 new in `tests/test_challengers.py`, covering the download, the rate limit,
  overlapping runs, the set filter, the carry grouping and the page).
- A first real run found MetaTFT sends `summoner_info` as text. It failed every game until that was fixed,
  red test first.
- Two early runs overlapped and ran into the rate limit. The fixes for that are the limit handling and the
  running mark above.
- The page was checked with no challenger games yet (empty state) and on your 97 games. The check on the first
  real challenger download follows once MetaTFT lifts its ban.
