"""The scheduled scripts must know a running game by the same names as the idle runner."""
import re
import unittest
from pathlib import Path

SCRIPTS = Path("/repo/scripts")
RUNNING = "League of Legends.exe", "TFTClient.exe", "TFTClient-Win64-Shipping.exe", "Wow.exe"
NOT_A_GAME = "Riot Client.exe", "RiotClientServices.exe", "LeagueClient.exe", "LeagueClientUx.exe", "wscript.exe", "WowUp.exe"


def seen(script, program):
    """Whether the script's question to Windows finds this program. It understands only equal and like."""
    asked = re.findall(r'from Win32_Process where ([^"]+)"', (SCRIPTS / script).read_text())
    assert len(asked) == 1, script
    found = False
    for part in asked[0].split(" or "):
        how, name = re.fullmatch(r"name (=|like) '([^']+)'", part, re.I).groups()
        rule = re.escape(name).replace("%", ".*") if how == "like" else re.escape(name)
        found = found or bool(re.fullmatch(rule, program, re.I))
    return found


@unittest.skipUnless(SCRIPTS.exists(), "the repository is not mounted")
class Playing(unittest.TestCase):
    def test_the_scripts_know_the_games(self):
        for script in "daily.vbs", "refresh.vbs", "game-look.vbs":
            for program in RUNNING:
                self.assertTrue(seen(script, program), f"{script}: {program}")
            for program in NOT_A_GAME:
                self.assertFalse(seen(script, program), f"{script}: {program}")

    def test_same_names_as_the_idle_runner(self):
        line = re.search(r"^\$GAMES = (.+)$", (SCRIPTS / "idle.ps1").read_text(), re.M).group(1)
        games = re.findall(r"'([^']+)'", line)
        self.assertLessEqual({"League of Legends", "TFTClient", "Wow"}, set(games))
        for script in "daily.vbs", "refresh.vbs", "game-look.vbs":
            for name in games:
                self.assertTrue(seen(script, name + ".exe"), f"{script}: {name}")


class IdleRunner(unittest.TestCase):
    @unittest.skipUnless(SCRIPTS.exists(), "the repository is not mounted")
    def test_one_thread_for_each_process(self):
        """Else every process starts a thread for each processor of the PC, and they fight over the few that the container has."""
        text = (SCRIPTS / "idle.ps1").read_text()
        for name in "OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS":
            self.assertIn(f"'{name}=1'", text)

    @unittest.skipUnless(SCRIPTS.exists(), "the repository is not mounted")
    def test_the_chain_starts_it_and_keeps_the_image_new(self):
        self.assertIn(r"\scripts\lab.vbs", (SCRIPTS / "refresh.vbs").read_text())
        # waited for: the daily job right after it opens a lab container, and the image is not built beside one
        step = [x for x in (SCRIPTS / "refresh.vbs").read_text().splitlines() if x.startswith("sh.Run") and "lab.vbs" in x]
        self.assertTrue(step[0].endswith(", 0, True"), step)
        text = (SCRIPTS / "lab.vbs").read_text()
        self.assertIn(r"\scripts\idle.ps1", text)
        self.assertIn("log -1 --format=%H -- lab tftcoach", text)
        self.assertIn("ps -q --filter ancestor=tft-lab", text)      # never while a lab run is going
        self.assertIn("-t tft-lab ", (SCRIPTS / "setup.ps1").read_text())

    @unittest.skipUnless(SCRIPTS.exists(), "the repository is not mounted")
    def test_the_processors_are_limited(self):
        text = (SCRIPTS / "idle.ps1").read_text()
        self.assertRegex(text, r"\$MOST = 11 ")
        self.assertRegex(text, r"\$MOST_WORKING = 6 ")


if __name__ == "__main__":
    unittest.main()
