import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from tftcoach import challengers, gate, metatft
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

    def by_hand(self, go=True, n=None, left=1000):
        """`fights fetch` as typed, with a fake MetaTFT; after `left` answers another job is refused."""
        (self.d / "lab").mkdir(exist_ok=True)
        if go:
            gate.go_file(self.d).write_text(json.dumps({"at": NOW - 60}), encoding="utf-8")
        (self.d / "challengers" / "boards.json").write_text(json.dumps(
            {"url": {f"g{i}": f"https://matches3.metatft.com/{i}.json" for i in range(20)}}), encoding="utf-8")
        self.log, moment, sent_at = [], [NOW], []

        def wait(s):
            moment[0] += s

        def site(*a, **k):
            sent_at.append(moment[0])
            if len(sent_at) == left:
                gate.stop(self.d, "answer 403 to another", moment[0])
            return io.BytesIO(json.dumps(recording()).encode())
        with mock.patch("urllib.request.urlopen", side_effect=site) as sent, mock.patch("time.sleep", wait):
            new = fights.by_hand(self.d, n, now=lambda: moment[0], log=self.log.append, sleep=wait)
        self.assertTrue(all(b - a >= gate.GAP - 1e-6 for a, b in zip(sent_at, sent_at[1:])), "the gate's speed holds here too")
        return new, sent.call_count

    def test_started_by_hand_it_goes_through_the_gate(self):
        self.assertEqual(self.by_hand(go=False), (None, 0))
        self.assertIn("nobody has written down", self.log[-1])
        self.assertEqual(self.record("start"), [], "a run that may not ask is no run")
        self.assertEqual(self.by_hand(n=2), (2, 2))
        self.assertEqual([json.loads(x)["job"] for x in gate.log_file(self.d, NOW).read_text().splitlines()], ["fights"] * 2)

    def test_when_the_door_shuts_it_stops_and_keeps_what_it_has(self):
        self.assertEqual(self.by_hand(left=5), (5, 5))
        self.assertEqual(len(fights.read_all(self.d, "challengers")), 5)
        self.assertIn("waiting for a new go", self.why())
        self.assertEqual(self.record("failed"), [], "a game that was not asked for did not fail")
        self.assertEqual(self.by_hand(go=False), (None, 0))
        gate.stop_file(self.d).unlink()
        self.assertEqual(self.by_hand(), (15, 15), "after a new go: the rest")

    def test_a_door_that_closes_between_two_looks_is_no_failure(self):
        def shut(u):
            raise gate.Closed("shut")
        self.fetch(shut)
        self.assertEqual((len(self.asked), self.why(), self.record("failed")), (1, "stopped", []))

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

    def record(self, what):
        return [e for e in challengers.read_record(self.d) if e["what"] == what]

    def why(self):
        return self.record("finish")[-1]["why"]

    def test_the_record_says_how_the_run_ended(self):
        def limited(u):
            raise challengers.RateLimited(u, 900)
        def offline(u):
            raise OSError("no network")
        def no(u):
            raise refused(403)
        def broken(u):
            raise refused(500)
        for get, n, want in ((offline, None, "offline"), (offline, 2, "offline"), (limited, None, "rate limit"), (no, None, "refused"),
                             (broken, None, "failures in a row"), (lambda u: recording(), 3, "only a part was asked for"),
                             (lambda u: recording(), None, "complete")):
            self.fetch(get, n)
            self.assertEqual(self.why(), want)
        self.assertEqual({e["job"] for e in self.record("finish")}, {"fights"})
        self.assertEqual({e["id"]: e["ended"] for e in self.record("got")}, {f"g{i}": NOW for i in range(20)})

    def test_a_crashed_run_leaves_no_finish(self):
        def stop(u):
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.fetch(stop)
        self.assertEqual((len(self.record("start")), self.record("finish")), (1, []))

    def test_lost_games_come_last_and_never_stop_a_run(self):
        def gone(u):
            if int(u.rsplit("/")[-1]) < 15:
                raise refused(404)
            return recording()
        # refused(404) is an ordinary failure: many in a row stop the first run, later ones ask for the others first
        for _ in range(15):
            self.fetch(gone)
            if self.why() == "complete":
                break
        self.assertEqual(self.why(), "complete")
        self.fetch(gone)
        self.assertEqual((self.why(), len(self.asked)), ("complete", 15), "every lost one is asked for once more")
        self.assertEqual(len(fights.lost(challengers.read_record(self.d))), 15)
        def limited(u):
            raise challengers.RateLimited(u, 900)
        self.fetch(limited)
        self.assertEqual((self.why(), len(self.asked)), ("complete", 1), "stops asking, yet nothing else was left")
        self.fetch(lambda u: recording())
        self.assertEqual(len(fights.read_all(self.d, "challengers")), 20, "one that comes back is taken")

    def test_a_lost_game_that_only_times_out_leaves_the_run_complete(self):
        self.urls(1)
        def gone(u):
            raise refused(404)
        def offline(u):
            raise OSError("timed out")
        self.fetch(gone)
        self.fetch(offline)
        self.assertEqual((self.why(), len(self.asked)), ("complete", 1))
        self.urls(2)
        self.fetch(offline)
        self.assertEqual(self.why(), "offline", "g1 was never settled")

    def test_an_answer_counts_even_if_the_run_then_crashed(self):
        self.urls(3)
        def get(u):
            if len(self.asked) == 1:
                raise ValueError("no")          # not an answer
            if len(self.asked) == 2:
                return recording()
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.fetch(get)
        self.assertEqual(len(fights.failures(challengers.read_record(self.d))), 1)

    def test_an_address_only_the_record_still_holds(self):
        rec = challengers.Record(self.d, "games", NOW - 9, lambda *_: None)
        rec.game("old", "http://x/old", NOW - 99)
        self.fetch(lambda u: recording())
        self.assertIn("http://x/old", self.asked)

    def test_a_file_that_cannot_be_read_yet_counts_as_downloaded(self):
        self.urls(1)
        with mock.patch.object(fights, "compact", side_effect=KeyError("x")):
            self.assertEqual(self.fetch(lambda u: recording()), 0)
        events = challengers.read_record(self.d)
        self.assertEqual((self.why(), self.record("failed")), ("complete", []))
        self.assertTrue(fights.downloaded(self.d, events)("g0"))
        self.assertEqual(self.fetch(lambda u: self.fail("asked")), 1, "read from disk once the code can")

    def test_a_file_of_no_use_is_written_down(self):
        self.urls(1)
        with mock.patch.object(fights, "compact", return_value=None):
            self.fetch(lambda u: recording())
        self.assertEqual([e["id"] for e in self.record("unusable")], ["g0"])
        (self.d / "lab" / "skip.json").unlink()
        self.fetch(lambda u: self.fail("asked"))
        self.assertTrue(fights.downloaded(self.d, challengers.read_record(self.d))("g0"))

    def test_an_answer_that_is_no_recording_is_a_failure(self):
        self.urls(1)
        self.fetch(lambda u: ["no"])
        self.assertEqual((len(self.record("failed")), self.why()), (1, "complete"))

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


class Control(unittest.TestCase):
    """A run of nothing but timeouts asks for one recording that is already here, to learn if it was offline."""
    urls, fetch, record, why = Fetch.urls, Fetch.fetch, Fetch.record, Fetch.why

    def setUp(self):
        Fetch.setUp(self)
        self.urls(1)
        fights.fetch(self.d, get=lambda u: recording(), sleep=lambda s: None, log=lambda *_: None, now=lambda: NOW - 86400)
        self.urls(2)                                 # g0 is here, g1 is still to come
        self.raw = fights.raw_path(self.d, "g0").read_bytes()

    def site(self, control):
        """g1 always times out; asking for g0 again gives `control`."""
        def get(u):
            if u.endswith("/1"):
                raise OSError("timed out")
            if isinstance(control, Exception):
                raise control
            return control
        return get

    def days(self):
        return {i: len(d) for i, (d, _) in fights.failures(challengers.read_record(self.d)).items()}

    def test_an_answer_makes_the_day_count(self):
        new = self.fetch(self.site(recording()))
        self.assertEqual((self.asked, self.why(), self.days()), (["http://x/1", "http://x/0"], "complete", {"g1": 1}))
        self.assertEqual([e["id"] for e in self.record("control")], ["g0"])
        self.assertTrue(self.record("finish")[-1]["answered"])
        self.assertEqual((new, len(self.record("got")), len(fights.read_all(self.d, "challengers"))), (0, 1, 1), "not counted twice")
        self.assertEqual(fights.raw_path(self.d, "g0").read_bytes(), self.raw, "not saved again")

    def test_silence_does_not(self):
        self.fetch(self.site(OSError("timed out")))
        self.assertEqual((len(self.asked), self.why(), self.days()), (2, "offline", {}))
        self.assertEqual([e["id"] for e in self.record("failed")], ["g1"], "the control is no failed game")

    def test_an_error_page_is_an_answer(self):
        self.fetch(self.site(refused(404)))
        self.assertEqual((self.why(), self.days()), ("complete", {"g1": 1}))

    def test_a_refusal_or_a_rate_limit_still_stops(self):
        for no, why in ((refused(403), "refused"), (challengers.RateLimited("u", 900), "rate limit")):
            self.fetch(self.site(no))
            self.assertEqual((len(self.asked), self.why()), (2, why))

    def test_none_after_a_refusal_an_answer_or_a_stop(self):
        for exc in (refused(403), challengers.RateLimited("u", 900), refused(500)):
            def get(u):
                raise exc
            self.fetch(get)
            self.assertEqual(self.asked, ["http://x/1"])
        self.asked = []
        fights.fetch(self.d, pause=0, get=lambda u: self.asked.append(u) or self.site(None)(u), sleep=lambda s: None,
                     log=lambda *_: None, now=lambda: NOW, stop=lambda: "stopped for a game" if self.asked else "")
        self.assertEqual((self.asked, self.record("control")), (["http://x/1"], []))

    def test_none_when_nothing_failed(self):
        self.fetch(lambda u: recording())
        self.fetch(lambda u: self.fail("asked"))
        self.assertEqual(self.record("control"), [])

    def test_five_failures_in_a_row_ask_too(self):
        self.urls(20)
        def get(u):
            if u.endswith("/0"):
                return recording()
            raise OSError("timed out")
        self.fetch(get)
        self.assertEqual((len(self.asked), self.why(), len(self.days())), (fights.MAX_FAILS + 1, "failures in a row", fights.MAX_FAILS))

    def test_three_such_days_make_the_game_permanently_missing(self):
        for n in (0, 0, 1, 2):
            self.assertEqual(fights.lost(challengers.read_record(self.d)), set())
            fights.fetch(self.d, pause=0, get=self.site(recording()), sleep=lambda s: None, log=lambda *_: None,
                         now=lambda: NOW + n * 86400)
        self.assertEqual(fights.lost(challengers.read_record(self.d)), {"g1"})


class LeftOver(unittest.TestCase):
    """MetaTFT leaves the last fight's win chance and traits standing in rounds it did not judge."""
    KINDS = ["PVP", "PVE", "PVP", "PVP", "PVP", "PVE", "PVP", "PVP", "PVP", "PVP", "PVP"]
    ODDS = [.6, .6, .6, .4, None, .7, .7, .4, .4, .6, "0.2"]
    KEPT = [.6, None, None, .4, None, None, None, .4, None, .6, .2]

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.g = recording()
        stages = json.loads(self.g["stage_data"])
        for s, kind, p in zip(stages, self.KINDS, self.ODDS):
            s["match_info"]["round_type"]["type"] = kind
            if p is not None:
                s["winrate_info"] = {"model_data": {"prediction": p, "player": {"sum_traits": {"A": 2}},
                                                    "opponent": {"sum_traits": {"B": 3}}}}
        self.g["stage_data"] = json.dumps(stages)
        self.who = names.Hasher(self.d)

    def test_a_value_left_over_is_dropped_with_its_traits(self):
        rounds = fights.compact(self.g, "mine", self.who)["rounds"]
        self.assertEqual([r["mt"] for r in rounds], self.KEPT)
        self.assertEqual([(r["tr"], r["op_tr"]) for r in rounds],
                         [({}, {}) if p is None else ({"A": 2}, {"B": 3}) for p in self.KEPT])

    def test_the_card_and_the_lab_keep_the_same_values(self):
        t = metatft.to_timeline(dict(self.g, stage_data=json.loads(self.g["stage_data"])))
        self.assertEqual([r["win_chance"] for r in t["rounds"]], self.KEPT)

    def test_old_files_are_cleaned_once(self):
        with mock.patch.object(fights, "own_values"):
            old = fights.compact(self.g, "mine", self.who)
        self.assertEqual(old["rounds"][1]["mt"], .6)
        del old["own"]
        fights.write(self.d, "mine", [old])
        for _ in range(2):                          # a second pass must change nothing: 0.4 and 0.6 come back later on
            fights.clean(self.d, log=lambda *_: None)
            self.assertEqual(fights.read_all(self.d, "mine"), [fights.compact(self.g, "mine", self.who)])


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


class Seen(unittest.TestCase):
    """How many units MetaTFT's damage list names, beside the recorded boards."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.who = names.Hasher(self.d)

    def tracker(self, own, foe):
        return [{"team": t, "units": [{"name": n, "damage": 98765} for n in side]} for t, side in enumerate((own, foe))]

    def recording(self, **by_round):
        """by_round: r2_1=(own names, opponent names) or None."""
        g = recording()
        stages = json.loads(g["stage_data"])
        for i, s in enumerate(stages):
            label = s["match_info"]["round_type"]["stage"]
            t = by_round.get("r" + label.replace("-", "_"), (["TFT19_A"], ["TFT19_A", f"x{i}"]))
            if t is not None:
                s["damage_tracker"] = self.tracker(*t)
        return dict(g, stage_data=stages)

    def rounds(self, **by_round):
        return {r["r"]: r for r in fights.compact(self.recording(**by_round), "challengers", self.who, "g")["rounds"]}

    def test_the_four_states(self):
        r = self.rounds(r2_1=(["TFT19_A"], ["TFT19_A"]), r2_2=(["TFT19_A"], ["TFT19_A", "TFT19_B"]),
                        r2_3=(["TFT19_A", "TFT19_B"], ["TFT19_A"]), r2_5=None, r2_6=(["TFT19_A"], []))
        self.assertEqual([(r[k]["seen"], fights.boards(r[k])) for k in ("2-1", "2-2", "2-3", "2-5", "2-6")],
                         [([1, 1], "complete"), ([1, 2], "short"), ([2, 1], "short"), (None, "no tracker"), (None, "no tracker")])
        old = dict(r["2-1"])
        del old["seen"]
        self.assertEqual(fights.boards(old), "not read")

    def test_things_that_are_never_on_a_board_do_not_count(self):
        r = self.rounds(r2_1=(["TFT19_A", "DA_Pentakill19", "DA_KDA19"], ["TFT19_A", "DA_TheDrop", "DA_TheDropGold", "DA_VoidSpawn"]))
        self.assertEqual((r["2-1"]["seen"], fights.boards(r["2-1"])), ([1, 1], "complete"))
        r["2-1"]["seen"], r["2-1"]["op"] = [1, 2], [["TFT19_A", 1, []], ["DA_VoidSpawn", 1, []]]
        self.assertEqual(fights.boards(r["2-1"]), "short", "a summon on the board does not stand in for a unit")

    def test_a_list_left_from_the_round_before_is_no_tracker(self):
        same = ["TFT19_A"], ["TFT19_A", "TFT19_B"]
        r = self.rounds(r2_1=same, r2_2=same, r2_3=None, r2_5=same, r2_6=(["TFT19_A"], ["TFT19_A"]))
        self.assertEqual([r[k]["seen"] for k in ("2-1", "2-2", "2-3", "2-5", "2-6")], [[1, 2], None, None, None, [1, 1]])

    def test_only_fights_between_players_and_no_damage_numbers(self):
        g = self.recording()
        g["stage_data"][3]["match_info"]["round_type"]["type"] = "PVE"
        c = fights.compact(g, "challengers", self.who, "g")
        self.assertIsNone(c["rounds"][3]["seen"])
        self.assertNotIn("98765", json.dumps(c))

    def test_a_list_kept_as_text_is_read_too(self):
        g = self.recording()
        for s in g["stage_data"]:
            s["damage_tracker"] = json.dumps(s["damage_tracker"])
        self.assertEqual(fights.compact(g, "challengers", self.who, "g"), fights.compact(self.recording(), "challengers", self.who, "g"))

    def store(self, *ids):
        rows = []
        for i in ids:
            fights._keep_raw(self.d, i, self.recording())
            g = fights._unmarked(fights.compact(self.recording(), "challengers", self.who, i))
            rows.append({k: g[k] for k in reversed(g)})      # older rows have another order of fields
        return rows

    def mark(self, **more):
        return fights.mark(self.d, log=lambda *_: None, today=lambda: "day", **more)["challengers"]

    def test_marking_adds_the_counts_and_nothing_else(self):
        rows = self.store("a", "b", "c")
        rows[1]["rounds"][4]["hp0"] = 1                      # the file now reads differently: leave the row alone
        fights.raw_path(self.d, "c").unlink()
        fights.write(self.d, "challengers", rows)
        before = fights.path(self.d, "challengers").read_bytes()
        self.assertEqual(self.mark(), {"marked": 1, "different": 1, "no file": 1})
        got = fights.read_all(self.d, "challengers")
        self.assertEqual([json.dumps(fights._unmarked(g)) for g in got], [json.dumps(g) for g in rows], "not even the order")
        self.assertEqual(got[1:], rows[1:])
        self.assertTrue(all("seen" in r for r in got[0]["rounds"]))
        self.assertEqual((self.d / "lab" / "before-seen-day" / "challengers.jsonl.gz").read_bytes(), before)

    def test_a_second_marking_never_replaces_the_copy(self):
        rows = self.store("a", "b")
        raw = fights.raw_path(self.d, "b").read_bytes()
        fights.raw_path(self.d, "b").unlink()
        fights.write(self.d, "challengers", rows)
        self.mark()
        copy = (self.d / "lab" / "before-seen-day" / "challengers.jsonl.gz").read_bytes()
        self.assertEqual(self.mark(), {"marked": 0, "different": 0, "no file": 1})
        fights.raw_path(self.d, "b").write_bytes(raw)
        with self.assertRaises(FileExistsError):
            self.mark()
        self.assertEqual((self.d / "lab" / "before-seen-day" / "challengers.jsonl.gz").read_bytes(), copy)
        self.assertEqual(fights.read_all(self.d, "challengers")[1], rows[1])

    def test_your_own_games_are_marked_from_the_local_store(self):
        row = fights.compact(self.recording(), "mine", self.who)
        fights.write(self.d, "mine", [fights._unmarked(row)])
        store = self.d / "store"
        store.mkdir()
        (store / "x").write_text(json.dumps(self.recording()), encoding="utf-8")
        with mock.patch.object(metatft, "decode", lambda b: json.loads(b)):
            self.assertEqual(fights.mark(self.d, store, lambda *_: None)["mine"], {"marked": 1, "different": 0, "no file": 0})
        self.assertEqual(fights.read_all(self.d, "mine"), json.loads(json.dumps([row])))


if __name__ == "__main__":
    unittest.main()
