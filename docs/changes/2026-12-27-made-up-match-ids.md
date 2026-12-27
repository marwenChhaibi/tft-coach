# Made-up match IDs in the web app's sample data (27 Dec 2026)

**What:** the 97 real match IDs in the frontend's sample data are now `MOCK_001` to `MOCK_097`. The same game has the
same made-up ID in every file, so links still work. Changed: `mocks/raw.ts`, `mocks/moments.json`,
`mocks/real-game.ts`, `__tests__/app.test.tsx`, `__tests__/lobby.test.tsx`, and the README line about the sample.

**Why:** the repo is public. With a real match ID anyone can look up the game and everyone who played it.

**Guard:** `__tests__/no-real-ids.test.ts` fails if a real-looking match ID, recorder ID or player ID appears in the
mocks or the frontend tests. It names the file, never the ID. The image build runs it too.

**Side effect:** the sample's generated boards and rounds are seeded from the ID, so they look different now. They were
made up before as well.

**Not changed:** the sample keeps the real end times, places and comps. Git history still holds the old IDs. The running
web container keeps the old sample until its next rebuild.
