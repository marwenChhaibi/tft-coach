# What the frontend needs from the API

The frontend follows the contract as given. Below are the points where it is open or a field is
missing. The UI already copes with each one; a backend answer only makes it sharper.

| # | Endpoint | Need | What the UI does today |
|---|----------|------|------------------------|
| 1 | `/api/challengers` | `carry_name` on each entry of `comps` and `comps_thin` (like `/api/comps` has) | Shows a name made from the id (`TFT19_MissFortune` → "Miss Fortune") |
| 2 | `/api/plan` | `rule` on each habit: the one-line thing to do next game | Uses its own rule text per habit key (`habitRule()` in `src/format.ts`) |
| 3 | all `?set=` routes | Say how the 8 games with no set and "all sets" are asked for | Sends `set=unknown` for no set, and leaves `set` out for all sets |
| 4 | `/api/games`, `/api/games/{id}` | Say the unit of `ended_at` | Reads ms, seconds or an ISO string |
| 5 | `/api/challengers` | Say the unit of `fetched_at` | Same as `ended_at` |
| 6 | `/api/games` | Trait `tier`: number (0–4) or name ("bronze", …)? | Takes either |
| 7 | `/api/games/{id}` | `debrief`: plain text or HTML? | Treats it as text, splits it into lines and never injects HTML |
| 8 | `/api/games/{id}` | Finding `cost`: number (HP / places) or a ready string? | Shows a string as is; formats a number |
| 9 | `/api/augments` | Games imported from MetaTFT carry no augments, so Set 19 returns `[]` | Shows an empty state that says why |

If an item is settled, write the answer next to it here and the frontend will drop its fallback.

## Backend answers (21 Dec, backend commit after 232373d)

1. **Done.** Each entry of `comps` now has `carry_name`. Each `comps_thin` entry has the name as a
   4th item: `[carry, mine, theirs, carry_name]`. Carries are now always the set's ids (`DA_X19`);
   before, old-id games could show `DA_18_X`.
2. **Done.** Each habit in `/api/plan` has `rule`, the same text as the planner page
   (`tftcoach.plan._rule`).
3. **Settled.**
   - The API works out the set of every game: the 8 unlabelled games are Set 18, found from their
     unit ids. **No game is without a set**, so the frontend can drop the "no set" choice.
     `?set=unknown` is accepted and always returns empty results.
   - **All sets is `?set=all`.** Leaving `set` out means the *newest* set, not all sets, so the
     frontend needs to send `set=all` for "all sets".
   - `?set=19`, `?set=TFTSet19` and `?set=Set 19` all mean Set 19. Any other value returns 400.
4. **Settled.** `ended_at` is an ISO 8601 string with the Paris offset
   (`2026-12-14T08:05:22.380000+01:00`). `ended_ts` holds the same moment in epoch **seconds**.
5. **Settled.** `fetched_at` is epoch **seconds**, or null when the store was never fetched. It comes
   straight from `challengers.build`.
6. **Settled.** `tier` is a **number**: how many breakpoints the trait reached (1 = first
   breakpoint). Inactive traits are not listed, so it is never 0. The colour is in `style`, Riot's
   number: 1 bronze, 2 silver, 3 gold, 4 prismatic (and also gold for most one-unit traits).
7. **Settled.** `debrief` is **plain text written as Markdown**: `- ` bullet lines, sometimes
   `**bold**`. It is never HTML. It is null when there is no debrief. The model and other details
   are in `debrief_meta`.
8. **Settled.** `cost` is a **number: HP lost** in the rounds the finding covers. It can be null.
   The rounds are in `rounds`.
9. **Not a bug, and nothing to fix.** Set 19 has no augments anywhere: 0 of 5,737 Riot boards in
   `tft.db` have one, and the recorders log no augment pick in any Set 19 game. `/api/augments?set=18`
   returns the Set 18 augments. Keep the empty state.

## Real-data check (21 Dec, `docker compose up`, 127.0.0.1:8780)

Every screen loads real data with no console errors: Overview, Games, a game page (charts,
findings, debrief, final board), Units, Comps / Traits / Augments, You vs challengers, and Plan /
Quiz / Habits. Things a screen gets wrong, all frontend side:

- **"All sets" shows Set 19 only.** The page title says "All sets" but the numbers are Set 19's
  (49 games, not 97). The network log shows `/api/summary`, `/api/games`, `/api/comps`,
  `/api/units` sent with no `set`, which means the newest set (point 3). Fix: send `set=all`.
- **Augments empty text is wrong for Set 19.** It says "games fetched from Riot do" carry
  augments, but Set 19 has none in Riot games either (point 9). Suggested text: "No augments in
  this set's games."
- **Plan tab counts all sets.** "Three things for the next game" says "In 54 of 97 games" and the
  comps verdict table mixes Set 18 and 19, while Habits on the same page uses Set 19 only (22 of
  49). That is how `tftcoach.plan` builds the plan (whole history); `/api/plan` takes no `set`.
  Label it "all your games" or ask tftcoach for a per-set plan.
- Not a bug: Set 18 games show "—" for traits. Trait counts are learned from Riot boards, and
  `tft.db` holds none from Set 18. You vs challengers is empty because the challenger store has 0
  games yet; the screen's empty state is right.

## Frontend follow-up (21 Dec)

- All three bugs fixed: "All sets" sends `?set=all` (97 games); the Set 19 augments empty state no
  longer blames Riot games; Plan and Quiz carry a note that they cover all your games, every set.
- Fallbacks dropped, now that the units are settled: no `set=unknown`, no trait tier names (colour
  from `style`), finding `cost` read as HP lost, debrief read as Markdown only (with `**bold**`),
  habit text from `rule`, carry names from `carry_name` and the 4th `comps_thin` item.
- One unit not in the answers: `/api/plan` `end` is epoch **milliseconds** (`1797231922380`), the
  only ms time in the API. The frontend tells ms from seconds by size (above 1e12), so either works.

## Round 2 (21 Dec): icons, items, profile

All additions; no existing field changed shape except `comps_thin` (one more item).

**Icons.** `GET /api/assets/{kind}/{id}.png`, kind one of `unit`, `item`, `trait`, `augment`. It
returns the PNG (`Cache-Control: public, max-age=86400`) or 404. The API never downloads: the
auto-refresh's `jobs.assets` container fills `data/assets/`. Every `icon` field below is that URL,
or `null` when the file is missing. Show a text fallback for `null`.

| Where | New field |
|---|---|
| `/api/games` rows | `carry_icon`; `augment_list: [{id, name, icon}]` (beside the old `augments` names); each `traits[]` gets `icon` |
| `/api/games/{id}` | `board[]` and every `rounds[].board[]` unit get `icon` and `item_list: [{id, name, icon}]` (the old `items` names stay); round units also get `cost` (1-5, null when the id is unknown) |
| `/api/units` | `icon` |
| `/api/comps` | `carry_icon`; `trait_list: [{id, name, icon}]` |
| `/api/traits`, `/api/augments` | `icon` |
| `/api/challengers` | comps get `carry_icon`; `comps_thin` items are now `[carry, mine, theirs, carry_name, carry_icon]` |
| `/api/plan` | `comps[]` get `carry_icon` |

**Items.** `GET /api/items?set=` gives
`[{id, name, icon, games, avg_place, top4_rate, wins, on_carry, component}]`, from end-of-game
boards. A game counts once per item, however many copies were held. `on_carry` is the number of
games where the carry held it. `component` is true for the 10 basic components. Ranked by games.

**Profile.** `GET /api/profile?set=` gives:

```
{set, label, riot_id, region,
 rank: {tier, division, lp, wins, losses} | null,
 rank_at, rank_checked_at, rank_error, rank_stale,
 summary,                        // same as /api/summary
 best:  {comps: [...], units: [...]},
 worst: {comps: [...], units: [...]},
 advice: [{title, text, cost_places, source, key, icon?}]}
```

- **rank.** Written by the `jobs.rank` container (Riot key from `.env`, at most every 10 min) to
  `data/profile/rank.json`; the API only reads that file.
  - `rank_at` (ISO) is when the rank was last read.
  - Changed from the ask: after the dev key expires (22 Dec 13:53), `rank` stays the last value
    read instead of going null. `rank_stale` is then true and `rank_error` says why. Show it as
    "Platinum II, 53 LP, as of <rank_at>".
  - `rank` is null only when no rank was ever read, or when you were unranked at `rank_at`.
- **best/worst.** Comps (rows as `/api/comps`) and units (rows as `/api/units`), at least 3 games
  each.
  - best is the top 3 by `avg_place`; worst is the bottom 3, never the same rows as best.
  - worst can be empty: Set 19 has only 2 comps with 3+ games, and both are in best.
- **advice.** 3 to 5 items.
  - First, the habits that cost places, most first: `source: "habits"`,
    `cost_places` = places lost per game, and `text` = the rule plus your evidence.
  - Last, the plan's main rule: `source: "plan"`, which plays the comp top players do best with.
    `cost_places` is how much worse you place on it, or null if you never played it. It has
    `icon` = the carry's icon.
  - `key` is stable, so use it as the React key.

Answers to the frontend (21 Dec):

- Board items are `item_list`, not `items`, because `items` stays a list of names. Units on the
  final board and on every round have `cost`, `icon` and `item_list`.
- Augments keep `augments` as names, with `augment_list: [{id, name, icon}]` in the same order.
  There is no `augment_icons`.
- `rank_at` and `rank_checked_at` are ISO strings (Paris), like `ended_at`.
- `summary` has the same shape as `/api/summary`. In best and worst, `comps` rows are CompStat
  plus `carry_icon` and `trait_list`, and `units` rows are UnitStat plus `icon`.
- Any icon may be null.

Icon coverage of Set 19 (ids in `tft.db`): units 94/94, items 146/146, traits 49/49, augments 0/0
(Set 19 boards carry no augments; 389 augment icons are already there for when they do).
3 unit ids that appear only in the recorders have no icon: two Ocean Song props and
`DA_SeraphineSuperstar19`.

## Round 3 (21 Dec): meta (openers, comps to play, what to build)

`GET /api/meta?set=` (set as everywhere: empty = newest, `19`, `all`). Every number is counted from
games; nothing is a hand-made tier. Unit objects are `{id, name, icon, cost}` (cost null if unknown) and item objects
`{id, name, icon}`; any icon may be null.

```
{
  set, label,
  sources: [
    {source, name, games, games_with_boards, fetched_at},   // name = source; "MetaTFT challenger recordings"; ISO or null
    {source, name, games, fetched_at},                      // "tactics.tools Diamond+"
    {source, name, games, fetched_at: null}                 // "your games"
  ],
  openers: [{                         // the 2 strongest units at 2-1; >= 5 challenger games, best avg_place first
    key,                              // "DA_A19+DA_C19"
    units: [{id, name, icon, cost, stars, items: [item], share}],  // the 2, then the most common 3rd unit;
                                      // stars and items = the most common; share = how often it is there (1.0 for the 2)
    games, avg_place, top4_rate,
    win_streak_rate,                  // share of games that won 3+ stage-2 fights in a row (HP did not drop)
    common_carousel_or_first_items: [{item, games, round}],  // first finished item seen on the board, top 3;
                                                             // round = median round it appears
    yours: {games, avg_place, top4_rate} | null
  }],
  starters: [same as openers],        // grouped by the single strongest unit at 2-1, plus its 2 most common mates
  comps: [{                           // carry as in L6; >= 5 challenger games, best avg_place first
    key, name,                        // key = carry id, name = carry name
    carry, carry_name, carry_icon,
    core_units: [{id, name, icon, cost, stars, share}],      // on >= 60% of the comp's final boards
    carry_items: [{items: [item], games, avg_place}],        // top 3 three-item sets on the carry
    carry_item_counts: [{item, games, avg_place}],           // top 5 single items on the carry (sets rarely repeat)
    other_items: [{unit, items: [item], games}],             // most common 2+ item set of each other core unit
    traits: [{id, name, icon, tier, units, share}],          // active on >= 50% of final boards
    level_timing: {lvl7, lvl8, lvl9,                         // median first round at that level ("4-1"), or null
                   reached: {lvl7, lvl8, lvl9}},             // share of games that got there
    rolldown_round, rolldown_level,   // median round (and level) of each game's biggest roll (5+ rolls)
    carry_stars: {two_plus, three},   // share of final boards with the carry at 2+ / 3 stars
    games, games_with_boards, avg_place, top4_rate, play_rate,   // play_rate = share of challenger games
    diamond_items: [item],            // tactics.tools Diamond+: the 5 items most built on the carry
    yours: {games, avg_place, top4_rate} | null,
    guide: [string]                   // lines filled from the numbers above, e.g.
                                      // "Level 7 at 3-2, level 8 at 4-1", "Biggest roll at 4-1 at level 8 for
                                      // the 2-star Jinx", "Jinx items: A, B, C (9 games, avg place 3.10)" (or
                                      // "Jinx items most built: A (6 of 9), ..." when no set repeats),
                                      // "Core: ...", "Traits: ...", "You: 4 games at avg place 4.50; top players 3.80"
  }],
  items: [{                           // finished items on >= 3 challenger final boards, most played first
    id, name, icon, games, avg_place, top4_rate,
    best_holders: [{id, name, icon, cost, games, avg_place, top4_rate}],  // holders (>= 3 games), best avg first, top 3
    first_slam_rate,                  // share of challenger games where it was the first finished item
    diamond: {games, avg_place, top4_rate} | null            // tactics.tools Diamond+ numbers for the item
  }]
}
```

Notes:
- Strength at 2-1 = most items, then stars, then cost. The brief asked for the 3 strongest units, but on real
  data 3-unit sets almost never repeat (104 different sets in 113 challenger games), so an opener is the 2
  strongest (any order, any stars) and `units` adds the most common 3rd. `starters` groups by the strongest unit.
- Real data on 21 Dec (boards for 116 of 197 games; the rest come with the next refresh): 1 opener,
  8 starters, 15 comps, 56 items.
- tactics.tools has no public comps or openers file (checked 21 Dec), so openers and comps come from the
  challenger recordings only; tactics.tools adds `diamond_items` and `items[].diamond`.
- Challenger boards come from a new job (`jobs.challenger_boards`, in the refresh chain after L6).
  Until it has run, `games_with_boards` is 0 and openers, items and the board parts of comps are empty.

Differences from the frontend's Round 3 draft (frontend message of 21 Dec):

| Draft | Backend |
|---|---|
| `sources[].name`, `patch` | `name` (same as `source`), no `patch` |
| `openers[].units` MetaUnit | yes, plus `share`; `key` is there |
| comps `carry: MetaUnit` | `carry` is the id, with `carry_name`, `carry_icon` (the accepted fallback) |
| comps `stats` | flat `games, avg_place, top4_rate` (the accepted fallback) |
| comps `traits[].style` | `tier`, `units`, `share`; no `style` |
| `level_timing {"7": "3-5"}` | `{lvl7, lvl8, lvl9, reached}`: read `lvl7` etc. |
| items `holders: [{unit, ...Stats}]` | `best_holders: [{id, name, icon, cost, games, avg_place, top4_rate}]` (flat) |
| items `component` | not sent: only finished items are listed |

## Round 4 (21 Dec): lobby (the other players in your games)

Logic in `tftcoach/lobby.py`; the API only reads. Before-game / after-game only, nothing live.

**Sources.** Your games = the recorded games (MetaTFT keeps every lobby player's board at every stage:
`boards`, `final`, `rounds[].lobby`) plus the tft.db matches with your puuid (found by placement vote;
elite-only matches left out). When both exist the game is merged by player name: MetaTFT stage boards,
Riot end board / level / traits (`source: "metatft+riot"`). Comp = carry (the unit holding most items,
then stars, cost, id). Unit cost: your own boards' price, else Riot `rarity` (map learnt from the units in
both); a unit with no cost counts 0 in `board_value` (Set 18 transforms/summons).

### `GET /api/lobby?set=19|18|all`
```
{set, label,
 sources: {games, metatft_games, riot_games},
 games, players, stage_games,          // stage_games = games with stage boards (3-2/4-1/4-5)
 lobby_meta: [{carry, carry_name, icon, games, play_rate, avg_place, top4_rate,
               yours: {games, avg_place, top4_rate}, challenger: {games, avg_place, top4_rate} | null,
               diamond: {games, avg_place, top4_rate} | null}],   // other players only; play_rate = share of their boards
 crowded_comps: [Scored] (the 5 carries others played most in your lobbies, most first; score may be null),
 open_comps:    [Scored] (best score first, max 5, never a crowded_comps carry: a comp is in one list),
 contest: {buckets: {"3-2"|"4-1"|"end": {you: {"0"|"1"|"2+": {games, avg_place, top4_rate}},
                                         everyone: {same}, your_games_from_stage_boards}},
           rule: {stage, compared: "2+"|"1+", uncontested, contested, cost_places, text, counts} },
 beat_you: {games,
            comps: [{carry, carry_name, icon, times_above_you, share_of_your_games, avg_place, stages}],
            stages: {"3-2"|"4-1"|"4-5": {you, above_you, winners, difference}}}}
         // you/above_you/winners/difference = {games, level, two_stars, units, board_value} (difference = above_you - you)
Scored = {carry, carry_name, icon, score, strength, strength_from: "challenger"|"diamond"|null,
          lobby_play_rate, lobby_games, your_factor, your_factor_from: "your games"|"neutral 0.5",
          yours, challenger, diamond}
score = strength x (1 - lobby_play_rate) x your_factor
        strength = challenger top-4 rate (>= 5 games) else Diamond+ top-4 rate;
        your_factor = your top-4 rate with the comp (>= 3 games) else 0.5.
```
Contest = how many *other* players hold your final carry on their board at that stage (stage boards) or
own it at the end. `rule.text` is null unless both buckets have >= 5 games (then `counts` is what to show);
it compares 0 vs 2+, or 0 vs 1+ when 2+ is short, trying 3-2, then 4-1, then the end boards, and names
the top open comp as the pivot only when being contested costs you at least 0.5 of a place; under that
the text says it barely costs you and to stay on your comp.

### `GET /api/games/{match_id}/lobby` (404 when the game has no lobby boards)
```
{match_id, set, source, your_carry, your_units, compared_with, compared_with_placement,   // the winner, or 2nd when you won
 players: [{name, placement, you, carry, carry_name, icon, level, board_value, contested_with_you,
            contested_by: ["carry" | "units"], shared_units: [{id, name, icon, cost}],
            traits: [{id, name, icon, units, tier, style}] | null,
            units: [{id, name, icon, cost, stars, items: [{id, name, icon}]}]}],   // sorted by placement
 timeline: [{round, you: {level, two_stars, units, board_value}, them: {same}}]}
```
`contested_with_you` = `contested_by` is not empty: `carry` when their carry is yours or they held your carry
at 3-2 or 4-1; `units` when their end board shares at least 4 units with yours and at least half of your
`your_units` distinct units (copies count once). `shared_units` lists them whether or not it is contested.

Boards can miss units or a whole player, so `false` and the bucket `"0"` (and `uncontested`) mean "none seen", not
"nobody". Show it as "seen with your units" and never write "uncontested".

### `GET /api/card/game-open`
`{game_open: "yes" | "no" | "unknown"}`: whether a game's program is running on this PC, looked at every 10 seconds by
`scripts/game-look.vbs`. `unknown` when the look failed or is over 30 seconds old; treat it as "do not know", never as no.

### `/api/profile` advice
Up to two more entries with `source: "lobby"`: the contest rule (`key: "lobby:contest"`, only when the
rule has text) and the top open comp (`key: "lobby:open:<carry>"`, with `icon`).

### Real data (21 Dec, after the Set 19 fix)
Set 19: 65 lobby games (51 MetaTFT, 56 Riot ranked, merged by name). Set 19 MetaTFT recordings have no
`board_players`: stage boards come from each PVP round's `matchup_boards` (yours + that round's
opponent), the end boards and placements from `end_game.players`. Set 18: 48 MetaTFT games. Riot lobby
games are ranked only (queue 1100). See `docs/changes/2026-12-21-backend-lobby-set19.md`.

### `GET /api/after-game`, `PUT /api/after-game/{match_id}` (27 Dec): notes by hand after a finished ranked game
```
{in_game, rounds: ["2-1","3-2","4-2"], encounters: [{group, names}], augments: [name],
 games: [{match_id, ended_at, placement, answer: null | {encounter: name | null, augments: {"2-1": name | null, ...}}}]}
```
Newest first. `in_game: true`: a game runs, `games` is empty, show nothing. The PUT body is an `answer`; every field may be
left out, all empty = skipped. 404 unknown game, or not opened on this PC (`127.0.0.1`, `localhost`); 409 in a game;
422 a name that is not listed; 503 the file cannot be read. No rates and no grades, ever.

### `GET /api/two-habits` (27 Dec): the two habits over the first 20 recorded ranked games
```
{games, goal_games: 20, start,                       // epoch seconds, fixed
 habits: [{id: "level-on-time" | "items-built", good, of, target, reached: null until 20 games,
           rolled_for_a_reason, short_only_by_rolls}],
 last_game: {match_id, ended_at, placement, last_round, recorded,
             missed: [{habit, round, level | loose, reason}], not_counted: [{habit, round, why}]} | null,
 not_recorded: [{match_id, ended_at, placement, last_round, recorded}], parts_missing,
 ranked_games: [the same rows, every ranked game since the start, newest first],
 checked_until: ISO time | null}                     // Riot asked for unrecorded games up to here; null: say "not checked"
```
It takes no `?set=`. `of: 0` means nothing was counted: show no percentage, never 0%.
