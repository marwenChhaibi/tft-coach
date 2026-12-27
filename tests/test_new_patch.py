"""scripts/new_patch.py on copies of the two real tables. The dates here are made up: none is a confirmed patch date."""
import calendar
import contextlib
import importlib.util
import io
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "new_patch.py"
FILES = ("lab/tftlab/patches.py", "backend/app/periods.py")
URL = "https://example.org/made-up"


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@unittest.skipUnless(all((ROOT / f).exists() for f in FILES) and SCRIPT.exists(), "the whole repo is not in this image")
class TestNewPatch(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for f in FILES:
            (self.root / f).parent.mkdir(parents=True)
            shutil.copy(ROOT / f, self.root / f)
        self.tool = load(SCRIPT)
        last = load(self.root / FILES[1]).TABLE[-1]
        self.set_n, self.minor = (int(x) for x in last[0].split("."))
        self.new = f"{self.set_n}.{self.minor + 1}"
        self.y = last[2] + 1                                            # always after the last real line

    def run_(self, *extra, patch=None, day=None, following=None, source=URL):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.tool.main(["--patch", patch or self.new, "--date", day or f"{self.y}-01-06",
                            "--next", following or f"{self.y}-01-20", "--source", source, *extra], self.root)
        return out.getvalue()

    def texts(self):
        return [(self.root / f).read_bytes() for f in FILES]

    def tables(self):
        return [load(self.root / f) for f in FILES]

    def test_shows_the_change_and_writes_nothing(self):
        before = self.texts()
        self.assertIn(f'+    ("{self.new}", "{self.new}", {self.y}, 1, 6, "{URL}"),', self.run_())
        self.assertEqual(self.texts(), before)

    def test_a_made_up_game_of_6_january_gets_a_label(self):
        six = calendar.timegm((self.y, 1, 6, 12, 0, 0))
        lab, api = self.tables()
        self.assertTrue(lab.stamp(self.set_n, six)["uncertain"])
        self.run_("--write")
        lab, api = self.tables()
        self.assertEqual([r[:5] for r in lab.TABLE], list(api.TABLE))
        self.assertEqual((lab.NEXT, api.NEXT), ((self.y, 1, 20),) * 2)
        self.assertIn(f"to {self.new}", lab.stamp(self.set_n, six)["why"])      # the day itself is on either side
        self.assertIn(f"to {self.new}", api.at(self.set_n, six)["why"])
        after = calendar.timegm((self.y, 1, 7, 9, 0, 1))                         # the first sure moment
        self.assertEqual(lab.stamp(self.set_n, after), {"patch": self.new, "period": self.new, "uncertain": False, "why": ""})
        self.assertEqual((api.at(self.set_n, after)["period"], api.at(self.set_n, after)["why"]), (self.new, ""))
        self.assertTrue(lab.stamp(self.set_n, calendar.timegm((self.y, 1, 20, 12, 0, 0)))["uncertain"])

    def test_a_mid_patch_goes_in_after_it(self):
        self.run_("--write")
        self.run_("--write", "--period", self.new + "b", day=f"{self.y}-01-09")
        lab, api = self.tables()
        self.assertEqual([r[:5] for r in lab.TABLE], list(api.TABLE))
        self.assertEqual(api.TABLE[-1][:2], (self.new, self.new + "b"))

    def test_refuses_and_writes_nothing(self):
        before = self.texts()
        for kw in ({"day": "2020-01-06"}, {"following": f"{self.y}-01-06"}, {"source": "a friend"},
                   {"patch": f"{self.set_n}.1"}, {"patch": f"{self.set_n + 1}.1"}):
            with self.subTest(**kw), self.assertRaises(SystemExit):
                self.run_("--write", **kw)
        self.assertEqual(self.texts(), before)

    def test_windows_line_ends_stay(self):
        for f in FILES:
            p = self.root / f
            p.write_bytes(p.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        self.run_("--write")
        for t in self.texts():
            self.assertEqual(t.count(b"\n"), t.count(b"\r\n"))


if __name__ == "__main__":
    unittest.main()
