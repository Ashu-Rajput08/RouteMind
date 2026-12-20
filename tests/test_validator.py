import unittest

from validator import EXAMPLE, Visit, validate


class ValidatorTests(unittest.TestCase):
    def test_wait_service_exact_deadline_and_return(self):
        result = validate(EXAMPLE, [[0, 1, 2, 0], [0, 3, 0]])
        self.assertTrue(result.valid, result.errors)
        self.assertEqual(result.distance_tenths, 180)
        first = result.routes[0]
        self.assertEqual((first.load, first.return_time), (5, 150))
        self.assertEqual(first.visits, (Visit(1, 30, 50, 70), Visit(2, 90, 90, 100)))

    def test_broken_routes(self):
        for plan, reason in [
            ([[0, 2, 1, 0], [0, 3, 0]], "customer 1 starts at 8"),
            ([[0, 1, 2, 0]], "Missing customers: [3]"),
            ([[0, 1, 2, 0], [0, 1, 3, 0]], "duplicate customer"),
            ([[0, 1, 1, 2, 0], [0, 3, 0]], "duplicate customer"),
            ([[0, 1, 3, 0], [0, 2, 0]], "load 6 exceeds capacity"),
            ([[0, 1, 0], [0, 2, 0], [0, 3, 0]], "Fleet limit"),
            ([[0, 4, 0]], "unknown customer"),
            ([[0, 1, 2]], "depot 0"),
            ([[1, 2, 0]], "depot 0"),
            ([[0, 1, 0, 2, 0]], "depot 0"),
            ([[0, 0]], "at least one"),
            ([[0, True, 0]], "integers"),
            ([], "Missing"),
        ]:
            with self.subTest(plan=plan):
                result = validate(EXAMPLE, plan)
                self.assertFalse(result.valid)
                self.assertIsNone(result.distance_tenths)
                self.assertIn(reason, str(result.errors))

    def test_depot_hours_and_leg_truncation(self):
        for close in (10, 11):
            case = (1, 5, (0, 0, 0, 0, 3, close, 0), [(1, 1, 3, 1, 0, 7, 1)])
            result = validate(case, [[0, 1, 0]])
            self.assertEqual(result.routes[0].return_time, 102)
            self.assertEqual(result.valid, close == 11)
            if close == 10:
                self.assertIn("depot closes", result.errors[0])

    def test_exact_depot_close(self):
        case = (1, 5, (0, 0, 0, 0, 0, 9, 0), [EXAMPLE[3][2]])
        self.assertTrue(validate(case, [[0, 3, 0]]).valid)
