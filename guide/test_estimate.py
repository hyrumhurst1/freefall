"""Run from the repository root with python -m unittest guide.test_estimate."""

import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from decimal import Decimal

if __package__:
    from .estimate import main, remote
else:
    from estimate import main, remote


class Estimates(unittest.TestCase):
    def run_cli(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            main(args)
        return out.getvalue()

    def test_exact_cost(self):
        call = remote(list(map(Decimal, ("610.5", 900, 100, "0.43", "1.5"))))
        self.assertEqual(call.usd, Decimal("0.000537"))

    def test_example_matches_guide(self):
        text = self.run_cli("--example", "--steps", "10")
        self.assertIn("fictional", text)
        self.assertEqual([line.split() for line in text.splitlines()[-3:]], [
            ["Local", "1.100", "11.000", "0.000000"],
            ["Hybrid", "1.600", "16.000", "0.004600"],
            ["Cloud", "1.400", "14.000", "0.037000"],
        ])

    def test_overheads_and_overrides(self):
        text = self.run_cli("--example", "--steps", "2", "--local-ms", "700",
                            "--local-planner-ms", "300", "--cold-ms", "3000")
        self.assertEqual([line.split()[2] for line in text.splitlines()[-3:]],
                         ["5.000", "5.400", "2.800"])

    def test_no_silent_fallback(self):
        self.assertNotIn("Hybrid", self.run_cli("--local-ms", "520"))
        text = self.run_cli("--planner", "25", "100", "20", "1", "2",
                            "--vision", "50", "500", "10", "1", "2")
        self.assertNotIn("Local", text)
        self.assertIn("Cloud", text)

    def test_invalid(self):
        for args in [[], ["--local-ms", "-1"], ["--steps", "0", "--example"],
                     ["--local-ms", "nan"], ["--local-ms", "inf"], ["--example",
                     "--planner", "1", "0.5", "1", "1", "1"]]:
            with self.subTest(args=args), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.run_cli(*args)


if __name__ == "__main__":
    unittest.main()
