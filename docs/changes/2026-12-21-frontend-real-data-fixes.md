# Frontend: real-data fixes after the API answers

**What**

- "All sets" now asks the API for `?set=all`. It used to leave `set` out, which the API reads as the
  newest set, so All sets showed Set 19's 49 games instead of all 97.
- The augments empty state no longer says Riot games carry augments: no Set 19 game has any, from
  any source.
- Plan and Quiz show a note that they cover all your games, every set, and do not follow the set
  picker (`/api/plan` and `/api/quiz` take no set). The plan lead says "all 97 of your games".
- Dropped the fallbacks the backend answers made unneeded: `set=unknown`, trait tier names (colour
  now from `style` 1-4), text finding costs (now HP lost, "−55 HP"), HTML debriefs (now Markdown
  bullets with `**bold**` rendered as bold), the frontend's own habit rule text (now `rule`), and id
  prettifying where `carry_name` exists (also the 4th item of `comps_thin`).
- `toDate` reads ISO strings, epoch seconds and epoch ms: `/api/plan` `end` is in ms and showed
  "7 Dec 58941" when read as seconds.
- Mocks and tests follow the settled contract: the 8 unlabelled games are Set 18, no set means the
  newest set, new test that All sets sends `set=all` and shows 97.

**Why**

The backend's real-data run (commit 2147fb3) found the three bugs and settled every unit the
frontend had been guessing at, so the guesses only hid mistakes.

**Checked**

Typecheck and 26/26 tests in Docker; `docker compose up -d --build`, every screen on
127.0.0.1:8780 with real data, light and dark, desktop and 375 px mobile; `docker compose down`.
