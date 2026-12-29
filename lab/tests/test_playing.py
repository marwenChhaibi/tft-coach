"""The scheduled scripts must know a running game by the same names as the idle runner."""
import re
import unittest
from pathlib import Path

from tftcoach import gate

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


@unittest.skipUnless(SCRIPTS.exists(), "the repository is not mounted")
class RankDownload(unittest.TestCase):
    def setUp(self):
        self.lines = (SCRIPTS / "refresh.vbs").read_text().splitlines()
        self.at = [i for i, x in enumerate(self.lines) if "tftlab.ranks" in x and not x.lstrip().startswith("'")]

    def test_the_refresh_starts_the_first_asking_only(self):
        self.assertEqual(len(self.at), 1)
        self.assertRegex(self.lines[self.at[0]], r'python -m tftlab\.ranks run"')
        self.assertFalse([x for x in self.lines if "ranks again" in x])

    def test_hidden_not_waited_for_and_with_limits(self):
        i = self.at[0]
        cmd = "\n".join(self.lines[i - 3:i + 1])
        for x in "run --rm --pull never", "--cpus 1", "--memory 3g", "tft-lab":
            self.assertIn(x, cmd)
        self.assertNotIn("--name", cmd, "a dead container would keep the name and with it the download")
        start = next(x for x in self.lines[i + 1:] if "sh.Run" in x)
        self.assertTrue(start.endswith(", 0, False"), start)

    def test_only_with_a_go_of_its_own(self):
        """The go for the daily Challenger download must never start the ranks."""
        block = next(x for x in reversed(self.lines[:self.at[0]]) if x.startswith("If "))
        self.assertIn(r'fso.FileExists(repo & "\data\lab\ranks-go.json")', block)
        self.assertEqual(gate.go_file("data", "ranks").as_posix(), "data/lab/ranks-go.json")

    def test_only_where_a_list_was_made_and_after_the_image_and_the_daily_job(self):
        before = "\n".join(self.lines[:self.at[0]])
        self.assertIn(r'fso.FolderExists(repo & "\data\ranks")', before)
        self.assertIn(r"\scripts\lab.vbs", before)
        self.assertIn(r"\scripts\daily.vbs", before.split("lab.vbs")[-1])


if __name__ == "__main__":
    unittest.main()
