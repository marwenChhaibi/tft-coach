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
   (`2026-12-21T14:41:30.560000+01:00`). `ended_ts` holds the same moment in epoch **seconds**.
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
- One unit not in the answers: `/api/plan` `end` is epoch **milliseconds** (`1797860543717`), the
  only ms time in the API. The frontend tells ms from seconds by size (above 1e12), so either works.
