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
