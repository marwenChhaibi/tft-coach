# AI debrief on each game page

**What**
- A new section on the round pages, "Coach's notes", has 3–5 bullets from Claude (Opus 5.5). They
  explain what cost the most in that game and what to do differently next time.
- The program still computes every number. Claude sees only those numbers (placement, mistakes and
  the HP they cost, gold per stage, APM, and the final board graded with tactics.tools). It is told
  to use only them and invent nothing. Under the bullets, the page says that if a note and a number
  disagree, the number is right.
- New `debrief` command (`tftcoach/debrief.py`). It debriefs the 10 most recent games that have no
  debrief yet (`--last N`; 0 means all).
- Cost: the first 10 games came to $0.18 in total, about 1.8 cents a game (around 2,100 input and
  450 output tokens). Each game is paid once: the answer is kept in `data/debriefs/<match_id>.json`
  with its token counts and cost. Every run prints the running total.

**Why**
- The pages already list the numbers. A few plain sentences on the main cost of each game are
  quicker to read after a game than the tables.

**How**
- The work is split in two so that only one container has network:
  - `rounds` (`--network none`) writes `data/facts/<match_id>.json`, the computed numbers, and
    puts any existing debrief on the page.
  - `debrief` (network) sends a facts file that has no debrief yet and saves the answer.
  - The `debriefs` folder is part of the `rounds` fingerprint, so a new debrief rebuilds the pages.
- It uses the official `anthropic` SDK, pinned to 2.23.0 in the image and used only here.
  - Model `claude-opus-5-5` at effort `low`.
  - Server-side fallbacks are on (`fallbacks: "default"`).
  - A refusal is saved with empty text, so it is not paid again, and the page shows nothing for it.
  - A failed call (network, 5xx) saves nothing and is retried on the next run.
- The key comes from `ANTHROPIC_API_KEY` or a file mounted read-only at `/run/secrets/anthropic`.
  The launcher mounts `Desktop\claude api key.txt`. When neither is there, the command skips
  quietly.
- The hidden auto-refresh, which already never runs during a game, now does this:
  1. `stats`
  2. `rounds`
  3. `debrief`, only when the key file exists, so Docker never creates a folder in its place
  4. `rounds --if-changed`, so a new debrief reaches its page in the same run

**Tests**
- 99 pass in Docker (8 new in `tests/test_debrief.py`, with a fake client). They cover:
  - one call per game;
  - the most recent games only;
  - the model, fallbacks and no `temperature`;
  - cost;
  - refusal;
  - retry after a failure;
  - no key;
  - a key file with a label;
  - the page section, which escapes HTML.
- A real run debriefed 10 games for $0.18. Each debrief uses only numbers from its facts file.
