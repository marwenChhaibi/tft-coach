"""The two exam papers, on made-up ids."""
import unittest
import uuid

from tftlab import papers

IDS = [str(uuid.UUID(int=n * 7919 + 1)) for n in range(4000)]


class Papers(unittest.TestCase):
    def test_the_code_is_the_one_fixed_on_27_december(self):
        self.assertEqual("".join(map(papers.paper, IDS[:24])), "AABAAAAAABABAABBABABABAB")

    def test_about_half_each_and_every_game_once(self):
        out = papers.split(IDS)
        self.assertEqual(sorted(out["A"] + out["B"]), sorted(IDS))
        self.assertLess(abs(len(out["A"]) - 2000), 100)

    def test_a_game_never_moves_when_others_arrive(self):
        some, all_ = papers.split(IDS[:2500]), papers.split(IDS[::-1])
        for k in "AB":
            self.assertLessEqual(set(some[k]), set(all_[k]))

    def test_too_few_games_make_one_paper(self):
        self.assertEqual({k: len(v) for k, v in papers.split(IDS[:1999]).items()}, {"A": 1999, "B": 0})
        self.assertGreater(len(papers.split(IDS[:2000])["B"]), 0)

    def test_writing_of_the_id_does_not_matter(self):
        self.assertEqual(papers.paper(IDS[0].upper() + " "), papers.paper(IDS[0]))

    def test_no_id_and_twice_the_same_are_refused(self):
        for bad in ("", " ", None, 5):
            self.assertRaises(ValueError, papers.paper, bad)
        self.assertRaises(ValueError, papers.split, [IDS[0], IDS[0].upper()])
