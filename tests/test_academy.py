"""Layer 4: TFTAcademy import, round findings and the round-by-round page."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from tftcoach import academy, report, rounds

ME = "Me"
OTHERS = [f"P{i}" for i in range(1, 8)]
SHOPS = [["A", "B", "C", "D", "E"], ["F", "G", "H", "I", "J"], ["K", "L", "M", "N", "O"]]


def name(x):
    return x


class Events:
    """Builds the (key, round, data) stream TFTAcademy writes for one game."""

    def __init__(self):
        self.ev = []
        self.xp = 0

    def add(self, key, label, data):
        self.ev.append((key, label, None if data is None else json.dumps(data)))

    def lobby(self, label, my_hp, my_level, others=None, ranks=None):
        others = others or {p: (100, my_level) for p in OTHERS}
        ranks = ranks or {}
        st = {ME: {"index": 0, "health": my_hp, "xp": my_level, "localplayer": True, "rank": 0}}
        for p, (hp, lvl) in others.items():
            st[p] = {"index": 1, "health": hp, "xp": lvl, "localplayer": False, "rank": ranks.get(p, 0)}
        self.add("player_status", label, st)

    def play(self, label, kind="PVP", gold=10, level=3, hp_before=100, hp_after=100, outcome="victory",
             rolls=0, xp_buys=0, units=3, sold=0, others=None, ranks=None, send_outcome=True):
        self.add("round_type", label, {"stage": label, "name": kind, "type": kind})
        self.add("gold", label, gold)
        self.add("shop_pieces", label, {f"slot_{i + 1}": {"name": n} for i, n in enumerate(SHOPS[0])})
        for k in range(rolls):
            shop = SHOPS[1 + k % 2]
            self.add("shop_pieces", label, {f"slot_{i + 1}": {"name": n} for i, n in enumerate(shop)})
        if sold:   # buying units turns slots into "Sold": not a reroll
            self.add("shop_pieces", label, {f"slot_{i + 1}": {"name": "Sold" if i < sold else n}
                                            for i, n in enumerate(SHOPS[(rolls % 2) + 1 if rolls else 0])})
        for _ in range(xp_buys):
            self.xp += 4
            self.add("xp", label, {"level": level, "current_xp": self.xp, "xp_max": 100})
        self.add("board_pieces", label, {f"cell_{i}": {"name": f"U{i}", "level": "1"} for i in range(units)})
        self.add("battle_start", label, {})
        self.add("health", label, hp_after)
        self.lobby(label, hp_after, level, others, ranks)
        if send_outcome:
            self.add("round_outcome", label, {ME: {"outcome": outcome}})
        self.add("round_end", label, None)


def rnd(label, kind="PVP", hp_start=100, hp_end=100, outcome="victory", level=5, gold=20, units=None,
        bench=None, lobby_level=None):
    st = {"gold": gold, "level": level, "hp": hp_start}
    r = academy._new_round(label, kind, kind, st)
    r.update(fight_gold=gold, fight_level=level, units=units if units is not None else level,
             hp_end=hp_end, outcome=outcome, bench_items=bench,
             lobby={ME: {"hp": hp_end, "level": lobby_level or level, "rank": 0}})
    return r


def timeline(rs, placement=5, boards=None):
    return {"me": ME, "tier": "Gold IV", "rounds": rs, "augments": [], "boards": boards or {},
            "placement": placement, "match_id": "EUW1_1", "started_at": 1756900000}


def ref_for(labels, level=5.0, hp=80.0, n=20):
    return {lab: {"level": level, "hp": hp, "n": n} for lab in labels}


class ReplayTest(unittest.TestCase):
    def test_counts_rolls_xp_and_fight_state(self):
        e = Events()
        e.play("2-1", gold=30, level=4, hp_after=95, outcome="defeat", rolls=2, xp_buys=1, units=4)
        r = academy.replay(e.ev)["rounds"][0]
        self.assertEqual((r["rolls"], r["xp_buys"]), (2, 1))
        self.assertEqual((r["fight_gold"], r["fight_level"], r["units"]), (30, 4, 4))
        self.assertEqual((r["hp_start"], r["hp_end"], r["outcome"]), (100, 95, "defeat"))

    def test_buying_units_is_not_a_reroll(self):
        e = Events()
        e.play("2-1", sold=4)
        self.assertEqual(academy.replay(e.ev)["rounds"][0]["rolls"], 0)

    def test_shop_change_during_carousel_is_not_a_reroll(self):
        e = Events()
        e.add("round_type", "2-4", {"stage": "2-4", "name": "Carousel", "type": "Carousel"})
        for shop in SHOPS:
            e.add("shop_pieces", "2-4", {f"slot_{i + 1}": {"name": n} for i, n in enumerate(shop)})
        self.assertEqual(academy.replay(e.ev)["rounds"][0]["rolls"], 0)

    def test_local_player_found_and_early_outcome_resolved(self):
        e = Events()
        e.add("round_type", "1-2", {"stage": "1-2", "name": "PVE", "type": "Minions"})
        e.add("battle_start", "1-2", {})
        e.add("round_outcome", "1-2", {ME: {"outcome": "victory"}})   # before we know who "me" is
        e.add("round_end", "1-2", None)
        e.lobby("1-2", 100, 2)
        t = academy.replay(e.ev)
        self.assertEqual(t["me"], ME)
        self.assertEqual(t["rounds"][0]["outcome"], "victory")

    def test_missing_outcome_inferred_from_health(self):
        e = Events()
        e.play("3-1", hp_before=80, hp_after=70, send_outcome=False)
        e.play("3-2", hp_before=70, hp_after=70, send_outcome=False)
        lost, held = academy.replay(e.ev)["rounds"]
        self.assertEqual(lost["outcome"], "defeat")
        self.assertEqual(held["outcome"], "victory")

    def test_board_snapshot_overrides_live_unit_count(self):
        e = Events()
        e.play("4-1", level=7, units=6)
        e.add("board_players", "4-1", [{"stage": {"stage_main": 4, "stage_sub": 1},
                                         "board": [{"summoner": ME, "board": [{}] * 7}]}])
        self.assertEqual(academy.replay(e.ev)["rounds"][0]["units"], 7)


class LobbyTest(unittest.TestCase):
    def test_final_places_from_ranks_placement_and_health(self):
        e = Events()
        others = {p: (50 + i, 8) for i, p in enumerate(OTHERS)}
        others.update({"P1": (0, 6), "P2": (0, 7)})
        e.play("5-1", others=others, ranks={"P1": 8, "P2": 7})
        t = academy.replay(e.ev)
        t["placement"] = 3
        academy.finish_lobby(t)
        f = t["final"]
        self.assertEqual((f["P1"], f["P2"], f[ME]), (8, 7, 3))
        self.assertEqual(sorted(f.values()), list(range(1, 9)))
        self.assertEqual(f["P7"], 1)   # most health among survivors takes the best free place

    def test_benchmark_uses_top4_others_alive(self):
        t = timeline([rnd("3-2")], placement=1)
        t["rounds"][0]["lobby"] = {ME: {"hp": 90, "level": 9, "rank": 0},
                                   "A": {"hp": 80, "level": 6, "rank": 0},
                                   "B": {"hp": 60, "level": 4, "rank": 0},
                                   "C": {"hp": 0, "level": 9, "rank": 0},
                                   "D": {"hp": 10, "level": 3, "rank": 0}}
        t["final"] = {ME: 1, "A": 2, "B": 3, "C": 4, "D": 8}
        b = academy.benchmark([t])["3-2"]
        self.assertEqual((b["level"], b["hp"], b["n"]), (5.0, 70.0, 2))


class LoadTest(unittest.TestCase):
    def test_reads_finished_games_from_a_copy(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "tft-events.db"
            c = sqlite3.connect(db)
            c.execute("create table games (id text, started_at int, ended_at int, final_placement int, "
                      "queue_type int, match_id text, recording_file_path text)")
            c.execute("create table events (id integer primary key, game_id text, key text, round text, data text)")
            c.execute("insert into games values ('g1', 100, 200, 2, 1100, 'EUW1_1', null)")
            c.execute("insert into games values ('g2', 300, null, null, 1100, 'EUW1_2', null)")
            e = Events()
            e.play("2-1", hp_after=94, outcome="defeat")
            c.executemany("insert into events (game_id, key, round, data) values ('g1', ?, ?, ?)", e.ev)
            c.commit()
            c.close()
            before = db.read_bytes()
            games = academy.load(db)
            self.assertEqual([g["match_id"] for g in games], ["EUW1_1"])
            self.assertEqual(games[0]["placement"], 2)
            self.assertEqual(games[0]["rounds"][0]["hp_end"], 94)
            self.assertEqual(db.read_bytes(), before)

    def test_missing_file_is_a_clear_error(self):
        with self.assertRaises(FileNotFoundError):
            academy.load("/nowhere/tft-events.db")


class FindingsTest(unittest.TestCase):
    def test_early_lose_streak(self):
        rs = [rnd(f"2-{i}", hp_start=100 - 6 * (i - 1), hp_end=100 - 6 * i, outcome="defeat") for i in range(1, 6)]
        f = rounds.f_streak(timeline(rs), ref_for([r["round"] for r in rs]), name)
        self.assertEqual(f["hp"], 30)
        self.assertIn("5 fights in a row", f["title"])
        self.assertIn("lose streak", f["detail"])

    def test_late_streak_gets_late_advice(self):
        rs = [rnd(f"5-{i}", hp_start=60 - 10 * (i - 1), hp_end=60 - 10 * i, outcome="defeat") for i in range(1, 5)]
        f = rounds.f_streak(timeline(rs), {}, name)
        self.assertIn("This late", f["detail"])

    def test_a_win_breaks_the_streak(self):
        oc = ["defeat", "defeat", "victory", "defeat", "defeat"]
        rs = [rnd(f"2-{i + 1}", hp_end=95, outcome=o) for i, o in enumerate(oc)]
        self.assertIsNone(rounds.f_streak(timeline(rs), {}, name))

    def test_pve_does_not_break_the_streak(self):
        rs = [rnd("3-1", hp_end=95, outcome="defeat"), rnd("3-2", hp_start=95, hp_end=90, outcome="defeat"),
              rnd("3-7", kind="PVE", hp_start=90, hp_end=90, outcome="victory"),
              rnd("4-1", hp_start=90, hp_end=85, outcome="defeat"), rnd("4-2", hp_start=85, hp_end=80, outcome="defeat")]
        self.assertIsNotNone(rounds.f_streak(timeline(rs), {}, name))

    def test_behind_on_levels_needs_hp_cost(self):
        rs = [rnd("4-1", level=6, hp_start=60, hp_end=50, outcome="defeat"),
              rnd("4-2", level=6, hp_start=50, hp_end=45, outcome="defeat")]
        f = rounds.f_levels(timeline(rs), ref_for(["4-1", "4-2"], level=7.5), name)
        self.assertEqual(f["hp"], 15)
        self.assertIn("2 fights", f["detail"])
        cheap = [rnd("4-1", level=6, hp_start=60, hp_end=55, outcome="defeat")]
        self.assertIsNone(rounds.f_levels(timeline(cheap), ref_for(["4-1"], level=7.5), name))

    def test_thin_reference_is_ignored(self):
        rs = [rnd("6-1", level=6, hp_start=60, hp_end=30, outcome="defeat")]
        self.assertIsNone(rounds.f_levels(timeline(rs), ref_for(["6-1"], level=9, n=3), name))

    def test_levelled_ahead_but_losing(self):
        rs = [rnd("4-1", level=8, hp_start=40, hp_end=28, outcome="defeat")]
        f = rounds.f_ahead(timeline(rs), ref_for(["4-1"], level=6.5, hp=60), name)
        self.assertEqual(f["hp"], 12)
        self.assertIn("1 lost fight ", f["detail"])
        self.assertIn("averaged 60", f["detail"])

    def test_banked_gold(self):
        rs = [rnd("4-1", gold=62, hp_start=40, hp_end=30, outcome="defeat"), rnd("4-2", gold=70)]
        f = rounds.f_bank(timeline(rs), {}, name)
        self.assertEqual((f["hp"], f["rounds"]), (10, ["4-1"]))

    def test_empty_slot_only_from_board_snapshot(self):
        rs = [rnd("4-2", level=8, units=6, hp_start=40, hp_end=30, outcome="defeat")]
        self.assertIsNone(rounds.f_empty(timeline(rs), {}, name))       # live feed alone is not trusted
        snap = {"4-2": {ME: [{}] * 7}}
        f = rounds.f_empty(timeline(rs, boards=snap), {}, name)
        self.assertIn("7 units at level 8", f["detail"])
        full = {"4-2": {ME: [{}] * 8}}
        self.assertIsNone(rounds.f_empty(timeline(rs, boards=full), {}, name))

    def test_held_components(self):
        comp = "TFT_Item_Component_RecurveBow"
        rs = [rnd(f"3-{i}", bench=[(comp, 1)]) for i in range(1, 8)] + [rnd("4-1", bench=[])]
        runs = rounds.held_components(timeline(rs))
        self.assertEqual(runs, [(comp, "3-1", "3-7", 7)])
        self.assertEqual(rounds.held_components(timeline(rs[:6] + [rnd("4-1", bench=[])])), [])

    def test_analyze_orders_by_health_cost(self):
        rs = [rnd(f"2-{i}", hp_start=100 - 6 * (i - 1), hp_end=100 - 6 * i, outcome="defeat") for i in range(1, 5)]
        rs.append(rnd("3-1", gold=65, hp_start=76, hp_end=70, outcome="defeat"))
        a = rounds.analyze(timeline(rs), {}, name)
        self.assertEqual([f["key"] for f in a["findings"]], ["streak", "bank"])


class PageTest(unittest.TestCase):
    def game(self):
        rs = [rnd(f"2-{i}", hp_start=100 - 6 * (i - 1), hp_end=100 - 6 * i, outcome="defeat") for i in range(1, 6)]
        rs[-1]["board"] = [{"name": "Jinx", "stars": 2, "items": ["Bow", "Sword"]}]
        rs[2]["augment_pick"], rs[2]["augment_offers"] = "AugA", ["AugA", "AugB", "AugC"]
        return timeline(rs)

    def test_page_and_index(self):
        t = self.game()
        ref = ref_for([r["round"] for r in t["rounds"]])
        ref["2-5"]["n"] = 2            # thin point: must not be drawn
        a = rounds.analyze(t, ref, name)
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "games.json").write_text(json.dumps(
                {"EUW1_1": {"when": 5, "placement": 5, "comp": "Jinx reroll", "patch": "16.24", "top": "x", "l1": True}}))
            (Path(d) / "EUW1_1-rounds.html").write_text("old page")
            report.write_across(d, rounds.across([t], ref))
            path = report.write_rounds(d, t, a, ref, name)
            self.assertEqual(path.name, "EUW1_1.html")              # one page per game
            page = path.read_text(encoding="utf-8")
            self.assertIn("5th place with Jinx carry", page)
            self.assertIn("Fix these first", page)
            self.assertIn("1. Lost 5 fights in a row", page)
            self.assertIn("url=EUW1_1.html", (Path(d) / "EUW1_1-rounds.html").read_text())  # old link forwards
            self.assertIn("also offered: AugB, AugC", page)
            data = json.loads(page.split("<script type='application/json'>")[1].split("</script>")[0])
            self.assertIsNone(data[-1][2])                          # 2-5 reference hidden
            self.assertEqual(data[0][2], 80)
            entry = json.loads((Path(d) / "games.json").read_text())["EUW1_1"]
            self.assertEqual((entry["comp"], entry["when"], entry["l1"], entry["rounds"]),
                             ("Jinx reroll", 5, True, True))
            index = (Path(d) / "index.html").read_text(encoding="utf-8")
            self.assertIn("href='EUW1_1.html'>Jinx reroll", index)
            self.assertIn("vs top players + round by round", index)
            self.assertNotIn("-rounds.html", index)
            self.assertIn("Across your 1 recorded games", index)


if __name__ == "__main__":
    unittest.main()


class BuysTest(unittest.TestCase):
    def test_sold_slots_are_buys(self):
        e = Events()
        e.play("2-1", sold=2)
        r = academy.replay(e.ev)["rounds"][0]
        self.assertEqual(r["bought"], ["A", "B"])
        self.assertEqual(r["shops"], [SHOPS[0]])

    def test_rolls_add_shops(self):
        e = Events()
        e.play("2-1", rolls=2)
        self.assertEqual(academy.replay(e.ev)["rounds"][0]["shops"], [SHOPS[0], SHOPS[1], SHOPS[2]])


def shop_round(label, board, shops, bought=(), gold=20, hp_start=100, hp_end=100, outcome="victory"):
    r = rnd(label, hp_start=hp_start, hp_end=hp_end, outcome=outcome, gold=gold)
    r.update(board=[{"name": n, "stars": s, "items": []} for n, s in board], shops=shops, bought=list(bought))
    return r


class PassedCopiesTest(unittest.TestCase):
    BOARD = [("Ahri", 1), ("Leona", 2)]

    def test_skipped_copy_with_gold_left(self):
        t = timeline([shop_round("3-2", self.BOARD, [["Ahri", "X"]], hp_end=90, outcome="defeat")])
        f = rounds.f_passed(t, {}, name)
        self.assertEqual((f["key"], f["hp"], f["rounds"]), ("passed", 10, ["3-2"]))
        self.assertIn("Ahri ×1", f["detail"])
        self.assertEqual(f["title"], "Skipped 1 copy of your own units")

    def test_bought_copy_or_two_star_or_broke_is_fine(self):
        cases = [shop_round("3-2", self.BOARD, [["Ahri"]], bought=["Ahri"]),       # bought it
                 shop_round("3-2", self.BOARD, [["Leona"]]),                       # already 2-star
                 shop_round("3-2", self.BOARD, [["Ahri"]], gold=2),                # no gold left
                 shop_round("3-2", self.BOARD, [])]                               # no shop data
        for r in cases:
            self.assertIsNone(rounds.f_passed(timeline([r]), {}, name))

    def test_unit_you_sold_later_does_not_count(self):
        t = timeline([shop_round("3-2", self.BOARD, [["Ahri"]]),
                      shop_round("4-1", [("Leona", 2), ("Zed", 1)], [])])
        self.assertIsNone(rounds.f_passed(t, {}, name))

    def test_across_counts_only_games_with_shops(self):
        a = rounds.across([timeline([shop_round("3-2", self.BOARD, [["Ahri"], ["Ahri"]])]),
                           timeline([rnd("3-2")])], {})
        self.assertEqual(a["passed_per_game"], 2.0)


class EconomyTest(unittest.TestCase):
    def rounds_(self):
        a = rnd("2-1", gold=34)
        a.update(rolls=2, xp_buys=1, bought=["X", "Y"])
        b = rnd("2-2", gold=57)
        c = rnd("3-1", gold=8)
        c.update(rolls=5)
        return [rnd("1-3", gold=3), a, b, c]

    def test_interest_and_spend_per_stage(self):
        eco = rounds.economy(timeline(self.rounds_()))
        s2, s3 = eco["stages"]
        self.assertEqual((s2["stage"], s2["fights"], s2["interest"], s2["max_interest"], s2["full"]), ("2", 2, 8, 10, 1))
        self.assertEqual((s2["rerolls"], s2["xp"], s2["bought"], s2["avg_gold"]), (4, 4, 2, 45.5))
        self.assertEqual((s3["interest"], s3["rerolls"]), (0, 10))
        self.assertEqual(eco["total"]["interest"], 8)            # stage 1 left out

    def test_interest_caps_at_five(self):
        self.assertEqual([rounds.interest(g) for g in (None, -3, 9, 10, 49, 50, 120)], [0, 0, 0, 1, 4, 5, 5])

    def test_early_interest_split_by_placement(self):
        a = rounds.across([timeline(self.rounds_(), placement=2), timeline([rnd("2-1", gold=0)], placement=7)], {})
        self.assertEqual(a["early_interest"]["top4"], (8 / 3, 1))
        self.assertEqual(a["early_interest"]["bottom4"], (0.0, 1))

    def test_page_has_economy(self):
        t = timeline(self.rounds_())
        html_ = report.render_rounds(t, rounds.analyze(t, {}, name), {}, name)
        self.assertIn("<h3>Economy</h3>", html_)
        self.assertIn("about <b>8</b> gold of interest out of 15", html_)
