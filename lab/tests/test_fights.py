import json
import tempfile
import unittest
import urllib.error
from pathlib import Path

from tftcoach import challengers
from tftlab import fights, names

NOW = 1798000000.0
LABELS = ["1-2", "1-3", "1-4", "2-1", "2-2", "2-3", "2-5", "2-6", "2-7", "3-1", "3-2"]


def stage(label, place):
    units = [{"unit": "TFT19_A", "tier": 2, "items": ["IE"]}]
    return {"match_info": {"round_type": {"stage": label, "type": "PVP", "name": "x"}},
            "me": {"gold": "30", "health": "80", "xp": {"level": 5, "current_xp": 0, "xp_max": 10}},
            "board": {"board_pieces": {"c0": {"name": "TFT19_A", "level": "2"}}},
            "roster": {"player_status": {"Some Player": {"health": 80, "xp": 5, "rank": place}}},
            "round_start_health": {"player_status": {"Some Player": {"health": 80, "xp": 5}}},
            "matchup_boards": {"player_board": units, "opponent_board": units}, "rerolls": 1}


def recording(name="Some Player"):
    return {"summoner_name": name, "queue_id": "1100", "set": "TFTSet19", "datetime": NOW * 1000, "match_id": "KR_1",
            "stage_data": json.dumps([stage(x, 2) for x in LABELS]).replace("Some Player", name)}


def refused(code):
    return urllib.error.HTTPError("u", code, "no", None, None)


class Fetch(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        (self.d / "challengers").mkdir()
        self.urls(20)

    def urls(self, n):
        (self.d / "challengers" / "boards.json").write_text(
            json.dumps({"url": {f"g{i}": f"http://x/{i}" for i in range(n)}}), encoding="utf-8")

    def fetch(self, get, n=None):
        self.asked, self.slept, self.log = [], [], []

        def g(url):
            self.asked.append(url)
            return get(url)
        return fights.fetch(self.d, n, get=g, sleep=self.slept.append, log=self.log.append, now=lambda: NOW)

    def test_no_name_in_the_lab_file_and_the_raw_file_is_kept(self):
        self.assertEqual(self.fetch(lambda u: recording(), 3), 3)
        games = fights.read_all(self.d, "challengers")
        self.assertEqual(len({g["player"] for g in games}), 1)
        self.assertTrue(names.is_hashed(games[0]["player"]))
        self.assertNotIn("Some Player", json.dumps(games))
        self.assertTrue(games[0]["rounds"][5]["me"] and games[0]["rounds"][5]["op"])
        self.assertEqual(fights._read_raw(self.d, games[0]["id"]), recording())
        self.assertEqual(self.slept, [fights.PAUSE] * 3)

    def test_a_second_run_asks_only_for_the_rest(self):
        self.fetch(lambda u: recording(), 5)
        first = set(self.asked)
        self.assertEqual(self.fetch(lambda u: recording()), 15)
        self.assertFalse(first & set(self.asked))

    def test_a_kept_file_is_not_asked_for_again(self):
        self.fetch(lambda u: recording())
        fights.write(self.d, "challengers", [])
        self.assertEqual(self.fetch(lambda u: self.fail("asked")), 20)

    def test_stops_at_the_first_refusal(self):
        for code in fights.REFUSED:
            def get(u, code=code):
                raise refused(code)
            self.assertEqual(self.fetch(get), 0)
            self.assertEqual(len(self.asked), 1)

    def test_stops_at_a_rate_limit(self):
        def get(u):
            raise challengers.RateLimited(u, 900)
        self.fetch(get)
        self.assertEqual(len(self.asked), 1)

    def test_one_bad_file_is_passed_over_many_in_a_row_stop(self):
        def once(u):
            if len(self.asked) == 2:
                raise refused(500)
            return recording()
        self.assertEqual(self.fetch(once), 19)
        self.urls(60)

        def never(u):
            raise refused(500)
        self.fetch(never)
        self.assertEqual(len(self.asked), fights.MAX_FAILS)


class Hashing(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def test_same_name_same_hash_and_another_salt_another_hash(self):
        a, b = names.Hasher(self.d), names.Hasher(self.d)
        self.assertEqual(a("Some Player"), b(" some player "))
        self.assertNotEqual(a("Some Player"), a("Other Player"))
        self.assertNotEqual(a("Some Player"), names.Hasher(self.d / "elsewhere")("Some Player"))
        self.assertEqual(len(names.known(self.d)), 2)

    def test_a_plain_name_cannot_be_written(self):
        with self.assertRaises(ValueError):
            fights.write(self.d, "mine", [{"player": "Some Player"}])

    def test_old_files_are_converted_once(self):
        p = fights.path(self.d, "mine")
        p.parent.mkdir()
        import gzip
        with gzip.open(p, "wt", encoding="utf-8") as f:
            f.write(json.dumps({"id": "1", "player": "Some Player"}) + "\n")
        fights.hash_names(self.d, log=lambda *_: None)
        once = fights.read_all(self.d, "mine")
        fights.hash_names(self.d, log=lambda *_: None)
        self.assertEqual(once, fights.read_all(self.d, "mine"))
        self.assertTrue(names.is_hashed(once[0]["player"]))

    def test_your_games_stay_when_metatft_deletes_them(self):
        g = fights.compact(recording(), "mine", names.Hasher(self.d))
        fights.write(self.d, "mine", [g])
        (self.d / "empty").mkdir()
        self.assertEqual(fights.mine(self.d, self.d / "empty", log=lambda *_: None), [g])


if __name__ == "__main__":
    unittest.main()
