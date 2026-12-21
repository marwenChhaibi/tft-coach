# Setup for a new player (friend test)

**What:**
- `GETTING-STARTED.md` covers what to install (Docker Desktop, the MetaTFT app, an optional Riot key),
  a 10-minute setup, which page fills when, sharing, removal and fixes. `README.md` links to it.
- `scripts/setup.ps1` sets up a new PC with one command:
  - It checks that Docker is running and that the MetaTFT recordings exist, and stops with a plain message if not.
  - It makes an empty TFTAcademy folder when that optional recorder isn't installed, because the compose bind mount needs the folder to exist.
  - It builds the three images, starts the api and web services, registers the hidden "tft-coach refresh" task and runs it once.
  - The task has the same settings as on Marwen's PC: wscript //B, every 5 minutes and at log-on, IgnoreNew, a 15-minute limit, the user's own account.
  - Running it again is safe.
- `scripts/uninstall.ps1` removes the task, the containers and the images. It keeps `data/` and the recorders.
- `dist/` is git-ignored. It held a zip to send (superseded the same day by the public GitHub repo), made with
  `git archive --format=zip -o dist/tft-coach.zip HEAD`. Nothing personal goes in it: `.env` and `data/` are git-ignored.

**Why:** Marwen wants a friend to test the app on the friend's own games. Nothing in the code is tied to
Marwen's account: MetaTFT records only the PC owner's games, and the Riot ID is read only from `.env`.
What a new PC lacked was a way to install it.

**Checked:**
- Both scripts parse with no errors.
- A fresh copy was extracted from the would-be zip: 1.4 MB, no `.env`, no `data/`.
- Its three images built, and the frontend's `npm test` passed inside the build.
- `rounds` ran on an empty `data/` with an empty TFTAcademy folder and produced the reports.
- The API on that fresh data, with no `.env`, answered 200 on profile, games, meta, lobby, challengers, items and sets. The rank was empty, as expected.
- The test containers and images were removed. `setup.ps1` itself wasn't run on this PC, because it would replace the live task.
