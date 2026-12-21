# Public GitHub repo

**What:** The repo is published at <https://github.com/marwenChhaibi/tft-coach>, public, with the full history.
- `GETTING-STARTED.md` step 3 now installs with `git clone`, or with **Code → Download ZIP** for players without Git.
- Updating is now `git pull`.
- `README.md` ends with Riot's standard "not endorsed by Riot Games" notice, which Riot asks of public projects that use its API.

**Why:** Marwen asked for a public repo so a friend can install it from git instead of a zip sent by hand.

**Checked before pushing:** every version of every file in all 27 commits was scanned.
- No Riot key, Anthropic key, AWS key or GitHub token was ever committed. The only matches are the
  `RGAPI-paste-your-key-here` placeholder and a fake key in a test.
- `.env` and `data/` (games, rank, downloads) were never tracked.
- Commit metadata carries Marwen's name and email.
