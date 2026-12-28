# tft-coach

**New player? Start with [GETTING-STARTED.md](GETTING-STARTED.md)**: what to install, a one-command setup
(`scripts\setup.ps1`), and how to use the app at http://127.0.0.1:8780.

After-game TFT coach. It compares each of your games with ranked boards from
players on the challenger ladder, on the same patch, and lists 3–5 things that
went wrong, ranked by the gap in places they go with. That is a link, not proof of a cause.

Nothing runs while a game is open, and nothing gives advice during a match:
this stays inside Riot's third-party policy (learning tools after the game are
allowed; real-time "roll now / level now" advice is not).

## Layers

| Layer | What | Status |
|---|---|---|
| L0 | Patch names (CommunityDragon, auto-refresh each patch) + challenger ladder + their recent ranked games in SQLite | built |
| L1 | After-game report: comp strength, carry stars, carry items, level, unspent gold | built |
| L2 | Before-game planner | built: `data/reports/plan.html` |
| L3 | Recurring habits ranked by the gap in places they go with, week by week (index page) | built |
| L4 | Round-by-round report from TFTAcademy's log and MetaTFT's game store, against the lobby's top 4; economy, APM, auto-refresh | built |
| L5 | Practice quiz: your own decision points + what the ladder plays now | built: `data/reports/quiz.html` |
| L6 | You vs challengers round by round: top-ladder players' MetaTFT app recordings (level, gold, rolls, 2-stars, HP per round) | built: `data/reports/challengers.html` |

## Setup

1. Sign in at <https://developer.riotgames.com> and copy your development API key.
   It expires every 24 h; also apply there for a **personal API key** (no expiry)
   so the nightly sync can run by itself.
2. Create `.env` next to this README (copy `.env.example`):

   ```
   RIOT_API_KEY=RGAPI-...
   TFT_PLATFORM=euw1
   TFT_RIOT_ID=Name#TAG
   ```

   `.env` is git-ignored. Never paste the key into chat.

## Run (Docker only)

```powershell
docker build -t tft-coach .
docker run --rm --env-file .env -v "${PWD}/data:/data" tft-coach sync
docker run --rm --env-file .env -v "${PWD}/data:/data" tft-coach coach --last 5          # uses TFT_RIOT_ID from .env
docker run --rm -v "${PWD}/data:/data" tft-coach status
docker run --rm --network none -v "$env:APPDATA\TFTAcademy:/academy:ro" -v "$env:LOCALAPPDATA\Overwolf\CefBrowserCache\Default\IndexedDB\overwolf-extension_aheglebeeekjdnkljmpngplhpedgejncjhojnndh_0.indexeddb.blob:/metatft:ro" -v "${PWD}/data:/data" tft-coach rounds
```

Reports land in `data/reports/` (`index.html` lists your games). Each game has
one page, `<match>.html`: the 3 mistakes that go with the biggest gap in places first
("Fix these first"), then the coach's notes, the comparison with top players and the
round-by-round detail. A finding from the top-player comparison goes with the place
gap measured on top boards; a round habit goes with the gap between your own games
with and without it (L3), so both kinds rank on one scale.

- Riot's current client reports no patch number ("TFT Unreal Version ?.?.?.?"). Those games are
  compared with top players' games of the same set from the 14 days before the game.
- `sync --tiers challenger,grandmaster --games 20`: more tiers = bigger sample, longer
  first pull. With a development key (100 calls / 2 min) the first challenger pull
  takes about 1–2 h; later syncs only fetch new games.
- Tests: `docker run --rm --network none -v "${PWD}:/app:ro" --entrypoint python tft-coach -m unittest discover -s tests -t .`

### Auto-refresh

The scheduled task "tft-coach refresh" runs `scripts/refresh.vbs` every 5 minutes, hidden
(no window, skips while `League of Legends.exe` runs). It starts the `rounds --if-changed`
container, which exits in about 2 s unless a recorder saved a new game. Last output:
`data/refresh-last.log`.
When `.env` exists it also runs L1: `sync --tiers challenger,grandmaster --max-age-hours 12`
(downloads top players' games at most every 12 h) and `coach --last 5`; logs in
`data/l1-sync-last.log` and `data/l1-coach-last.log`. An expired key only fails that step.
Rebuild the image after a code change. Details and removal:
`docs/changes/2026-12-21-auto-refresh.md`.

### tactics.tools stats

`docker run --rm -v "$PWD/data:/data" tft-coach stats` downloads tactics.tools' Diamond+ unit
and item stats (last two days of ranked games) into `data/tactics/`, at most every 12 hours.
`rounds` then grades each Set 19 final board: unit average place and whether your items are on
the unit's most-built list. The auto-refresh runs it first. Details:
`docs/changes/2026-12-21-tactics-tools.md`.

### AI debrief

`docker run --rm -v "$PWD/data:/data" -v "<key file>:/run/secrets/anthropic:ro" tft-coach debrief`
asks Claude (Opus 5.5) for 3–5 bullets on each of your 10 most recent games that have none yet.
Claude only explains the numbers the program computed (`data/facts/`); it never sees anything else.
Each game is paid once, about 2 cents, and kept in `data/debriefs/`. `rounds` shows it as "Coach's
notes". The auto-refresh runs it when `Desktop\claude api key.txt` exists. Details:
`docs/changes/2026-12-21-ai-debrief.md`.

### Before your next game (L2)

`docker run --rm --network none -v "$PWD/data:/data" tft-coach plan` writes `data/reports/plan.html`,
linked at the top of the index. It is read before you queue and holds: the 3 habits that go with your worst places,
with one rule each, the level pace of the top 4 in your lobbies, the 8 carries challenger players
place best with over the last 14 days of the newest set (items, units, level, 2★ rate,
tactics.tools Diamond+ average), and your own comps in the same 14 days with keep / drop. `coach`
and the auto-refresh rebuild it after each game. Nothing reads a game in progress. Details:
`docs/changes/2026-12-21-l2-planner.md`.

### Practice quiz (L5)

`data/reports/quiz.html`, linked from the index and the plan page, is rebuilt with the plan. About 11
questions: up to 6 real decision points from your newest recorded games where the coach found a
habit that goes with worse places (state at that round, three moves, the coach's rule as the answer, the gap it goes with),
plus questions on the plan's numbers (items on winning carries, the best carry, level pace). Click
an answer to see why; the score counts as you go. Details: `docs/changes/2026-12-21-l5-quiz.md`.

### You vs challengers (L6)

The `challengers` command (network, once per UTC day, run by the auto-refresh) walks the top 300
of MetaTFT's global leaderboard and, for the players who record their games with the MetaTFT app,
downloads up to 15 of their newest ranked games of the last 14 days, each once. It keeps only a
per-round summary in `data/challengers/games.json`. `data/reports/challengers.html` puts your games
next to their top-4 finishes at the same rounds: level, gold, rolls so far, 2-star units, HP, the
biggest gaps in words, and when the big roll-down happens. Details:
`docs/changes/2026-12-21-l6-challengers.md`.

### The two sides of the app

The menu has a switch at the top. Old addresses (`/stats`, `/prepare`, `/lobby`…) still open the right page.

| **You**: your own games | **Meta**: what everybody plays |
|---|---|
| Home: where you stand, last games, one thing to work on | Comps: what to play now, one line per comp |
| Games: every game, and your trends | Units & items: what is strong at each rank, and on whom |
| My comps & units: what works for you | Openers & boards: how to start, the best board per level |
| Improve: plan, levels & gold, habits, against challengers, quiz | Your lobbies: what the others in your games play |

### Where the Meta side gets everybody's games

"Everyone, by rank", "Best boards by level", "Champion builds" and "Components" show what wins for all players in
the current set, not only for you. Units, items and traits by rank come from the collector below. The
`global_stats` job (network, once per UTC day after the list and the recordings, run by the auto-refresh) reads MetaTFT's public comp
statistics, one request a second, into `data/global/stats.json`. MetaTFT's comp totals do not cover all ranks and it does
not say which (Diamond and up since 25 December 2026): the API works it out and sends it as `scope`. Details:
`docs/changes/2026-12-22-stats-tab.md`, `docs/changes/2026-12-22-stats-rank-view.md` and
`docs/changes/2026-12-22-stats-units-items-traits-by-rank.md`.

### All sources in one database

The `collect` command (network, run by the auto-refresh, MetaTFT once per UTC day, the others at most every 12 h) puts MetaTFT's, tactics.tools'
and TFT Academy's numbers and all our raw Riot games into `data/collect/collect.db`, with the same games never counted
twice. tactics.tools' comps (Master+ to Platinum+, last three days) sit there under their own names (`tt_...`), apart from
MetaTFT's. `collect --report` shows what is in it. What to query, and what never to add together:
`docs/changes/2026-12-22-data-collector.md`.

## How findings are computed

For your game the coach finds top-player boards on the same patch with the same
carry (falling back to the same main trait), then for each check splits them into
"like yours" and "the better choice" and reports the gap in average placement.
Minimum samples: 200 boards on the patch, 30 on the comp, 10 per side.

These are associations from end-of-game data, not proof of cause: a board that
survives longer also ends with a higher level and more upgrades. When you rolled
or levelled is not in Riot's data; that needs the L4 timeline.

## Round by round (L4, no Riot key needed)

The TFTAcademy desktop app (Overwolf) keeps a log of every game it saw in
`%APPDATA%\TFTAcademy\tft-events.db`: your gold, level, health, shop, board,
bench items and augments each round, and every lobby player's health, level and
final place. TFTAcademy stopped recording on 4 Sep 2026.

MetaTFT (also Overwolf) has recorded most games since; now and then one is missing. It keeps one file per game
in its IndexedDB blob folder (path in the run command above): a snappy-compressed
V8 structured clone with a snapshot per round (gold at the fight, level and XP,
health, board, bench, item bench, every shop with buy flags, augments) plus every lobby player's health
and level and the final placements. `tftcoach/metatft.py` decodes those files with
the standard library only. It has no gold before the round, so
the "gold start" column only exists for TFTAcademy
games; XP buys are worked out from the XP gained between rounds. Augments come
from `overwolf_augments.picked_augment` (the pick is the slot that fills that
round) and `overwolf_augment_history` (every offer set, one per reroll), so a
page shows the pick, the other two in the final offer and what was rerolled
away. That works for Set 18 only: MetaTFT stored no augments for Set 19 (December), and Riot's data has none.
For Set 19 games the coach does not know which augments you took, and no finding takes them into account.

`rounds` (alias `academy`) reads whichever of the two folders is mounted, both
read-only, so the apps' files are never changed. Ranked games only by default
(`--all-queues` adds normal, Hyper Roll and Double Up).

The round-by-round part of each game page (`<match>.html`; old `-rounds.html`
links redirect there) has what went wrong, health and
level charts against the average of the players who finished top 4 in your own
recorded lobbies, roll-downs, augments (Set 18 only) and a table of every round. Findings:

- Lose streaks of 4+ PvP fights (PvE and carousels do not break a run).
- Behind the top 4 by a level or more, or a level or more ahead while still losing.
- Fighting with 60+ gold while losing (interest stops at 50).
- An empty board slot (counted from the end-of-game board snapshot only: the live
  board feed misses summons and transformed units).
- Item components left on the bench 7+ rounds.
- Skipped copies of your own 1-star units in the shop while going into the fight
  with 5+ gold (only units still on your final board; one stray copy under 10 HP is dropped).

Each page also has an economy table per stage (interest against the most possible,
fights at 50+, gold on rerolls and XP, units bought); the index compares early
interest in your top-4 games against the rest. MetaTFT games also show actions
a minute, for the game and per stage, and the index compares it the same way.

Each is measured by the health you lost in the rounds it covers. The reference is
the top 4 *at your rank*, not challengers, and only rounds with 8+ top-4 samples
are compared. TFTAcademy rerolls are counted from shop changes, so they can be off
by one or two; MetaTFT's count is exact once the free refresh each round is left out.

`sample/SAMPLE_1.html` is a report rendered from synthetic games, to show the layout.

---

TFT coach isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone
officially involved in producing or managing Riot Games properties. Riot Games and all associated properties
are trademarks or registered trademarks of Riot Games, Inc.
