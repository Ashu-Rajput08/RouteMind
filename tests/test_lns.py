"""In-memory development cases only."""
from itertools import permutations
import unittest
from unittest.mock import patch

from initial_routes import generate
from lns import Search, STRATEGIES
from synthetic import make_case
from validator import validate


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.case = make_case(split="dev", seed=0, n=4)
        self.search = Search(self.case, generate(self.case).routes)

    def test_small_against_enumeration(self):
        costs = []
        for order in permutations(range(1, 5)):
            for cut in range(1, 5):
                routes = [(0, *part, 0) for part in (order[:cut], order[cut:]) if part]
                check = validate(self.case, routes)
                if check.valid:
                    costs.append(check.distance_tenths)
        history = self.search.run(limit_ms=100)
        self.assertEqual({s.strategy for s in history}, set(STRATEGIES))
        self.assertTrue(all(s.after <= s.before for s in history))
        self.assertLess(history[-1].after, history[0].before)
        self.assertEqual(history[-1].after, min(costs))

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            Search(self.case, [(0,1,0)])

    def test_reject_missing_customer(self):
        before = self.search.routes
        with patch.object(self.search, "_repair", return_value=(((0,1,0),), "FEASIBLE", 1)):
            self.assertEqual(self.search.step("related").status, "REJECTED")
        self.assertEqual(self.search.routes, before)

    def test_timeout_keeps_plan(self):
        before = self.search.routes
        step = self.search.step("geographic", limit_ms=.001)
        self.assertEqual(step.status, "UNKNOWN")
        self.assertEqual(self.search.routes, before)

    def test_fixed_stops_and_size_limit(self):
        case = make_case(split="dev", seed=3, n=20, layout="random")
        # Wide windows keep this test independent of the initial heuristic.
        case = (2, 200, (0,50,50,0,0,3000,0),
                [(*r[:4],0,2900,r[6]) for r in case[3]])
        old = [(0,*range(1,11),0),(0,*range(11,21),0)]
        search = Search(case, old)
        step = search.step("worst", fraction=.5, limit_ms=25)
        self.assertEqual(len(set(step.removed)), 6)
        self.assertTrue(validate(case, search.routes).valid)
        for a,b in zip(old, search.routes):
            self.assertEqual([i for i in a if i not in step.removed],
                             [i for i in b if i not in step.removed])

    def test_no_gain_stops_early(self):
        case = (1, 1, (0,0,0,0,0,10,0), [(1,1,0,1,0,5,1)])
        search = Search(case, [(0,1,0)])
        self.assertEqual(len(search.run()), 4)
