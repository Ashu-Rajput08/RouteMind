"""Synthetic fixtures only. No files, benchmark cases or saved matrices required."""
import unittest

from initial_routes import NoPlanFound, generate
from validator import EXAMPLE, validate


def line_case(demands, fleet, capacity):
    depot = (0, 0, 0, 0, 0, 1000, 0)
    customers = [(i, i, 0, demand, 0, 900, 1)
                 for i, demand in enumerate(demands, 1)]
    return fleet, capacity, depot, customers


class InitialRoutesTests(unittest.TestCase):
    def test_waiting_and_deadlines(self):
        plan = generate(EXAMPLE)
        self.assertEqual(plan.routes, ((0, 1, 2, 0), (0, 3, 0)))
        self.assertEqual(plan.check.distance_tenths, 180)
        self.assertEqual(plan.check.routes[0].visits[1].start, 90)

    def test_retry_after_capacity_dead_end(self):
        # Packing 2+2 first leaves no space for the final 3. Retry with 3+2 twice.
        case = line_case([2, 2, 3, 3], 2, 5)
        plan = generate(case)
        self.assertEqual(plan.order, "largest demand")
        self.assertEqual([r.load for r in plan.check.routes], [5, 5])

    def test_no_partial_result(self):
        with self.assertRaises(NoPlanFound):
            generate(line_case([2, 2, 2], 2, 3))

    def test_late_return(self):
        case = (1, 1, (0, 0, 0, 0, 0, 8, 0), [(1, 4, 0, 1, 0, 5, 1)])
        with self.assertRaises(NoPlanFound):
            generate(case)

    def test_synthetic_sizes(self):
        for size in (10, 50, 200):
            with self.subTest(size=size):
                case = line_case([1] * size, size // 10, 10)
                plan = generate(case)
                self.assertTrue(validate(case, plan.routes).valid)
                self.assertEqual(len(plan.routes), size // 10)
