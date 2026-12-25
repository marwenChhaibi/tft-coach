# Two jobs writing to tft.db wait for each other

**What:** a job that finds `tft.db` in use now waits up to 60 seconds for it, as the collector already does. Before, it gave up after sqlite's own 5 seconds.

**Why:** the refresh starts the ladder sync without waiting for it, then runs the coach on the same file. On 25 December the sync stopped with "database is locked" while storing a game.

**Checked:** a new test holds the file for 7 seconds while a second job writes. It failed before the change and passes after it. All 212 tests of `tests/` pass in Docker.

**Limits:** a job that holds the file for more than a minute still makes the other one fail. The scheduled jobs use the fix once the `tft-coach` image is built again.
