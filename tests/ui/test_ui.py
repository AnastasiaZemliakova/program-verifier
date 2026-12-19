import unittest

from verifier.parser import ParseError
from verifier_ui.app import EXAMPLES, run_verification


class InterfaceTests(unittest.TestCase):
    def test_correct_program(self):
        result = run_verification(EXAMPLES[2]["source"], "z3")
        self.assertEqual(result["status"], "proved")
        self.assertEqual(len(result["conditions"]), 4)
        self.assertTrue(
            all(c["status"] == "proved" for c in result["conditions"])
        )

    def test_counterexample(self):
        result = run_verification(EXAMPLES[1]["source"], "z3")
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["model"]["x"], "0")
        self.assertEqual(result["focus"], 2)

    def test_loop_location(self):
        result = run_verification(EXAMPLES[3]["source"], "z3")
        failed_loop = next(
            c for c in result["conditions"]
            if c["name"].startswith("loop_preserve"))
        self.assertEqual(failed_loop["status"], "failed")
        self.assertEqual(failed_loop["line"], 5)
        self.assertEqual(result["focus"], 5)

    def test_parse_error(self):
        with self.assertRaises(ParseError):
            run_verification("not a program", "z3")

    def test_invalid_solver(self):
        with self.assertRaises(ValueError):
            run_verification(EXAMPLES[0]["source"], "missing")


if __name__ == "__main__":
    unittest.main()
