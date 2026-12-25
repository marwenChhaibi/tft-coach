# TFT tools and stat sources: what to add to our app

Checked on 22 December 2026 (Set 19, patch 19.2).

## The answer

**We don't need another overlay. We need better data on how a board grows, at your own rank.**

- The other tools are mostly live overlays and comp lists. Our own strength is different: a review
  of your own games, round by round, with a cost in places.
- Our weak spot is the "what to play and when" part. It rests on a few games per comp from top players.
- **MetaTFT has a public data file per comp that fixes this.** It holds boards at levels 4 to 7, final boards at
  level 7 and up, typical level timing, and results at each rank. The example I opened covers 80,162 boards.
- The main risk is Riot's block on memory reading. Our round-by-round review relies on MetaTFT's recordings, and
  they could stop around April 2027.

### Top 5

1. **Show how each comp grows, level by level**, from MetaTFT's comp files.
2. **Rank comps by results at your rank**, not by what challengers win with.
3. **Review your early boards** against the usual boards at the same level.
4. **Protect the round-by-round data** before April 2027.
5. **Add a roll-down trainer** that runs outside the game.

## For the stats tab: the better source

This is for the session building "strongest comps per level", "what to go into next" and the component tables.
I opened each file below once, with no login.

| Need | File | What it holds |
|---|---|---|
| List of comps | [comps_data](https://api-hc.metatft.com/tft-comps-api/comps_data) | 68 comps, 2,879,759 boards in total. Units, traits, average place and item builds for each comp. 38 comps have over 10,000 boards. |
| Boards at levels 4 to 7, and what they become | [comp_details](https://api-hc.metatft.com/tft-comps-api/comp_details?comp=431000&cluster_id=431) → `early_options` | 10 boards per level for that comp, each with a count and average place. |
| Final boards at level 7 and up | [comp_options](https://api-hc.metatft.com/tft-comps-api/comp_options) | 15,922 board line-ups sorted by comp and level, each with a count and average place. **Levels 5 and 6 are empty**, so use `early_options` there. |
| Level timing, rolls, results by rank, positions, daily trend | the same `comp_details` file | `levels`, `rerolls`, `ranks`, `positioning`, `trends`. |
| Best items per champion | [unit_items_processed](https://api-hc.metatft.com/tft-comps-api/unit_items_processed) | Top 10 items for each of 94 units, in order. **No average place per unit and item**, so keep tactics.tools for that. |
| Item recipes | [CommunityDragon](https://raw.communitydragon.org/latest/cdragon/tft/en_us.json) | 55 current-style items (`DA_` ids) with their two components. |

**How to join it up:** take the current id from
[latest_cluster_id](https://api-hc.metatft.com/tft-comps-api/latest_cluster_id), then ask for one `comp_details` per
comp. "What to go into next" is the reverse lookup: take a level 4 or 5 board and list every comp whose
`early_options` contains it.

**Traps:**

- **Don't compare average places across levels.** Level 9 boards look great because only healthy players reach
  level 9. Compare boards at the same level only.
- `early_options` counts are not games. In the example, level 6 adds up to 252,479 for a comp with 80,162 boards.
  They are probably rounds, but the file does not say so.
- The files do not state their rank or day range. The site's default filter is Platinum and up over 3 days, but I
  could not confirm that these files use it.
- Comp ids change when MetaTFT regroups comps. Never store them for long.
- `comp_details` is about 280 KB and names some players in `proComps`. Drop that part, and the `augments` part.
- Go slowly: the 38 bigger comps, once a day, one request every few seconds. MetaTFT has already rate-limited us once.
- MetaTFT's separate Early Comps page is only for its app users and supporters. Leave that page alone. If
  `comp_details` ever asks for a login, stop using it.

## Ranked improvements

Size: small = one sitting, medium = a feature with tests, large = several features.

| # | What | Why it helps you place better | Source | Riot rules | Size |
|---|---|---|---|---|---|
| 1 | **Comp paths**: level 4 → 5 → 6 → 7 → final board, with level timing | You know the next board before the game. It replaces samples of 3 to 10 games. | MetaTFT `comp_details` | OK as a fixed page made before the game | Medium |
| 2 | **Your-rank view** of every comp, with the number of boards beside it | The same comp can be good at one rank and average at another (example below). | `comp_details` → `ranks`; tactics.tools by rank | OK | Small |
| 3 | **Early board review**: your boards at levels 4 to 7 next to the usual ones | Long losing runs are your costliest habit, at about 1 place a game ([habits note](../changes/2026-12-21-l3-habits.md)). This shows where the board fell behind. | Your recordings + `early_options` | OK after the game | Medium |
| 4 | **Protect the recordings**: keep raw copies, and make the review useful from Riot data alone | Without this, the best part of the app may stop in 2027. | Your files + Riot API | OK | Medium |
| 5 | **Roll-down trainer**: practise a level 7 or 8 roll with real shop odds and a clock | You train the most rushed moment with nothing at stake. | [MetaTFT Set 19 tables](https://data.metatft.com/lookups/latest_TFTSet19_tables.json) (odds, pool, XP) | OK as a training tool outside the game | Medium to large |
| 6 | **Patch watch**: comps rising or falling this week | You drop a fading comp early. | `comp_details` → `trends`; tactics.tools past and current stats | OK | Small |
| 7 | **Personal Riot key** in place of the daily one | The match sync stops failing every day. | [Riot portal](https://developer.riotgames.com/docs/portal) | OK for private use only | Small |
| 8 | **Position check**: your carry's spot against the usual spots | It catches a carry that sits in the wrong place. | `comp_details` → `positioning` + your boards | OK after the game | Medium |
| 9 | **Component path review**: which components sat idle, and what they could have made | A smaller gain. Your item choices barely differ between good and bad games (33% against 31%, [our note](../changes/2026-12-21-tactics-tools.md)). | Your recordings + recipes | OK after the game | Medium |

**Example for number 2.** One Ashe and Annie comp averages 4.11 at Platinum (157,048 boards), 4.39 at Diamond (15,148)
and 4.50 at Master (3,402), in the
[same file](https://api-hc.metatft.com/tft-comps-api/comp_details?comp=431000&cluster_id=431).

### Do not build

- Live "buy", "skip" or "roll now" advice.
- Tracking opponents' boards or the unit pool during a game.
- Augment or Legend win rates.
- Anything that clicks, buys or rolls for you.

## What Riot allows

- **Not allowed:** apps that make decisions for the player, react to the live game, or scout opponents. Win rates
  for Legends and Legend augments are also banned ([TFT policy](https://developer.riotgames.com/docs/tft)).
- **Allowed:** fixed information that was available before the game, your own stats, and training tools
  ([TFT policy](https://developer.riotgames.com/docs/tft)).
- **Augments:** Overwolf tells its apps to show no augment win rates or average places at all
  ([Overwolf guide](https://dev.overwolf.com/ow-electron/guides/game-compliance/teamfight-tactics)). The safe choice
  is to show none. Our app has an augments page, so check what it shows for older sets.
- **Keys:** a daily key stops after 24 hours. A personal key allows 20 requests a second and 100 every 2 minutes, but
  not a public app ([portal](https://developer.riotgames.com/docs/portal)). The page gives no expiry for personal
  keys. If the app is opened to the public, it needs a production key.

**Memory block.** Since 6 October 2026, Riot blocks memory reading by unknown apps. Approved apps have until April 2027
to move to official data, and some features may go
([Riot support](https://support.riotgames.com/en-us/riot/performance/game-memory-access-removed-for-third-party-apps)).
The article names neither MetaTFT nor Overwolf. That our recordings could stop is my conclusion, not Riot's statement.

## Tools

"Live" means the feature needs the running game. Prices and features come from the linked pages. I did not install
or test any tool.

| Tool | Main features | What stands out | Free? | Live features |
|---|---|---|---|---|
| [MetaTFT](https://www.metatft.com) | Comps, units, items, explorer, trends, team builder, replays, match history ([site map](https://www.metatft.com/sitemap.xml)) | The deepest data, and it records your games | Site is free. Early Comps needs the app or support. Other paid extras unconfirmed. | Overlay, game recording |
| [TFT Academy](https://tftacademy.com) | Hand-picked comps, tier lists, overlay | Comps chosen by top players | Yes, with a paid plan from $2.99 a month | Overlay |
| [tactics.tools](https://tactics.tools) | Unit, item, trait and comp stats | Clean stats by rank | Site is free | None found |
| [OP.GG Desktop](https://op.gg/desktop/en/games/tft) | Comps, builder, overlays | Marks units in the shop | Price not checked | Shop marks, overlays |
| [TFTactics](https://www.overwolf.com/oneapp/TFTactics.gg-TFTactics) | Item cheat sheet, builder, champion stats, comps | Simple item lookup | Yes, with ads. Paid plan too. | Overlay |
| Mobalytics | Comps and overlay (unconfirmed: its site blocked me) | Unconfirmed | Free, Plus from $4.99 a month, [says a competitor](https://noxutft.com/best-tft-apps) | Overlay |
| Blitz | Unconfirmed: its site blocked me | Runs without Overwolf, [says a third party](https://hexgate.app/blog/lol-overlay-without-overwolf/) | Unconfirmed | Overlay |
| [LoLCHESS / DAK.GG](https://lolchess.gg) | Unconfirmed: I could not read its feature pages | Unconfirmed | Unconfirmed | DAK.GG has an [Overwolf app](https://www.overwolf.com/browse-by-game/teamfight-tactics) |
| [MetaBot.GG](https://metabot.gg/en/TFT/methodology) | Stats site and Overwolf app | Explains exactly how it counts | Price not checked | Not checked |
| [TFTSense](https://tftsense.gg/study-hall/best-tft-overlay/) | Live buy or skip calls, pool counts | Reads the screen | $3 a month or $17 once | **Conflicts with Riot's text, in my view** |
| [NoxuTFT](https://noxutft.com/best-tft-apps) | Auto-buy, auto-roll, scouting | Automation | €19.99 a month | **Conflicts with Riot's text, in my view** |

Overwolf lists 19 TFT apps in [its TFT category](https://www.overwolf.com/browse-by-game/teamfight-tactics).

**Browser extensions.** I found only tiny ones, and read their search listings, not the store pages:

- [Tftactics Item Filter](https://chromewebstore.google.com/detail/tftactics-item-filter/dnhbnedpdegfiomonhebcceaobchjiai):
  filters comps by the components you hold. About 5 users, last updated in 2023. The idea fits our plan page.
- [TFT Bookmarks](https://chromewebstore.google.com/detail/bbakdollmhhfgjdaginokkljkhmdhbni): saves filtered
  tactics.tools and MetaTFT pages. About 12 users.
- [Generic TFT Overlay](https://chromewebstore.google.com/detail/pejafobcmohmbaohiaiohcddnpdbfhjp): about 24 users.

**GitHub projects**

- [teamfight-simulator](https://github.com/tacticians-academy/teamfight-simulator): fight replay and roll-down
  practice, built for Set 6.5. Good ideas for number 5. I saw no licence, so do not copy its code.
- [tft-oracle](https://github.com/gregario/tft-oracle): lookup tools, including rolling odds. MIT licence.
- [tft-assets](https://github.com/ngocleek/tft-assets): game images. MIT licence.
- Some projects under the [TFT topic](https://github.com/topics/teamfight-tactics) play or buy for you. Avoid them.

## Stat sources

"Seen" means I opened the data myself today.

| Source | What it has | Sample | Freshness | Access | Rules | Use it? |
|---|---|---|---|---|---|---|
| [MetaTFT comp files](https://api-hc.metatft.com/tft-comps-api/comps_data) | Comps, boards by level, items, timing, ranks | Seen: 2,879,759 boards | Seen: updated today | Undocumented JSON, no key | [Site robots](https://www.metatft.com/robots.txt) allow all. The data host has no robots file. [Terms](https://www.metatft.com/terms) of 29 September 2026: we found no ban on automated access, but the data is theirs, so do not republish it. | **Yes, slowly** |
| [MetaTFT Set 19 tables](https://data.metatft.com/lookups/latest_TFTSet19_tables.json) | Shop odds, pool, XP, rounds | Not a sample | Seen: 15 December | JSON, no key | That host refused its robots file (403). Same terms as above. | Yes: one download per patch |
| [tactics.tools stats file](https://d3.tft.tools/stats2/general/1100/latest/1) | Units and items by rank | 593,769 Diamond+ boards in our saved copy | Last two days, per our own notes | JSON, already in our app | [Terms](https://tactics.tools/terms) of 2021 say nothing on scraping. [Robots](https://tactics.tools/robots.txt) allow it. | **Yes, keep** |
| [tactics.tools comps file](https://api.tft.tools/team-compositions/1/latest) | About 35 comp groups per rank: places, boards, items, emblems, by day and region | Seen 25 December: 294,915 Diamond+ boards | `latest` = last three days; a patch id in its place = that patch | JSON, no key, undocumented | Same as above. It holds player names, which we drop before saving. | **Yes, every 12 hours** |
| [tactics.tools home page](https://tactics.tools) | Comp groups, plus past and current stats | Seen: 367,881 for comps, 828,183 for stats. Unit not stated. | Not stated | Data inside the page | Same as above | No need: use the comps file |
| [TFT Academy comps](https://tftacademy.com/api/tierlist/comps?set=19) | Hand-picked comps and openers | Not a sample | Not stated | JSON, already in our card | [Robots](https://tftacademy.com/robots.txt) allow this path. Terms page not found. | **Yes, keep** |
| [Riot TFT API](https://developer.riotgames.com/apis#tft-match-v1) | Finished matches and ladders | You choose | Live | Free key | Official, best footing | **Yes** |
| [Data Dragon](https://ddragon.leagueoflegends.com/cdn/16.24.1/data/en_US/tft-champion.json) | Names, costs, images | Seen: 94 champions, 50 traits | Seen: 15 December | JSON, no key | Official. [May lag a patch](https://developer.riotgames.com/docs/tft). | **Yes: names and costs** |
| [CommunityDragon](https://raw.communitydragon.org/latest/cdragon/tft/en_us.json) | Items, traits, champions | Not a sample | Seen: 16 December | JSON, no key | No robots file. Community project. | Items yes. **Set 19 champions and traits are missing.** |
| [MetaBot.GG](https://metabot.gg/en/TFT/methodology) | Comp and unit stats | Newest 1,000,000 EU West boards, Iron to Diamond, by its own account | Every 12 hours, by its own account | Web pages | [Robots](https://metabot.gg/robots.txt) block its API | Read by hand, as a second opinion |
| [SeeMeta](https://seemeta.com/en/tft/set-19/overview) | Set 19 stats | Not stated | Page dated 22 December | Web pages | [Robots](https://seemeta.com/robots.txt) mostly allow | No need |
| [OP.GG](https://op.gg/tft) | Comps and stats | Not checked on its site | Not checked | Web pages | **[Terms](https://op.gg/policies/agreement) ban automated collection** | **Not by script** |
| [TFTactics](https://tftactics.gg) | Comps, item sheet | Unconfirmed | Unconfirmed | Web pages | [Robots](https://tftactics.gg/robots.txt) allow all | No need |
| [LoLCHESS](https://lolchess.gg) | Unconfirmed | Unconfirmed | Unconfirmed | Web pages | [Robots](https://lolchess.gg/robots.txt) block only search. Terms unread. | No need |

**Two useful corrections for our app**

- Our notes said tactics.tools has no public comp data. It does (corrected 25 December): one file per rank at
  `https://api.tft.tools/team-compositions/{rank}/latest`, where 0 = Master+, 1 = Diamond+, 2 = Emerald+,
  3 = Platinum+, 4 = GM+ (read in the site's own code). The site's comps page uses the same address with a patch id
  (16251 = 19.2b), so its numbers cover the whole patch and `latest` only the last three days.
- The free game-data files I opened do not say which traits each Set 19 champion has. Data Dragon has names and costs
  only, and CommunityDragon stops at Set 18. Our learned trait table is still needed.

## What I could not confirm

- Which ranks and days the MetaTFT comp files cover.
- What data a Riot match holds. The reference page did not load its details. Our own Set 19 matches carry no augments.
- Whether MetaTFT and Overwolf keep recording after April 2027. I found no statement from either.
- Features and prices for Blitz, Mobalytics and LoLCHESS from their own pages.
