"""Carrier rate tables and the disclaimers on every quote, record and claim."""

import contextlib
import io
import json
import os
import tempfile
import unittest

from agent_insure.__main__ import main
from agent_insure.core import DEFAULT_RATES, quote
from agent_insure.rates import from_dict, load

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE = os.path.join(HERE, "examples", "carrier-rates.json")


def cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue() + err.getvalue()


class RateTableTests(unittest.TestCase):
    def test_sample_table_rates_by_hand(self):
        r = load(SAMPLE)
        q = quote(10_000, ["payments", "browser_use"], ["human_approval", "audit_log"], 250_000, 1000, 0, r)
        # 250000 x 1.1% x (1.55 x 1.12) x (1 + 10000/250000) x (1 - 0.33) x 0.93
        self.assertAlmostEqual(q.annual_premium, 2750 * 1.55 * 1.12 * 1.04 * 0.67 * 0.93, places=1)
        self.assertIn("Example Mutual", q.worksheet["rates"])

    def test_default_rates_unchanged_and_labelled(self):
        q = quote(10_000, ["payments", "email"], ["human_approval", "audit_log"], 250_000)
        self.assertEqual(q.annual_premium, 3031.14)
        self.assertTrue(DEFAULT_RATES.illustrative)
        self.assertIn("not any carrier's filed rates", q.worksheet["rates"])

    def test_unrated_things_are_refused_not_defaulted(self):
        r = load(SAMPLE)
        with self.assertRaisesRegex(ValueError, "does not rate"):
            quote(1, ["trading"], [], 1000, 1000, 0, r)
        with self.assertRaisesRegex(ValueError, "gives no credit for"):
            quote(1, ["email"], ["rollback"], 1000, 1000, 0, r)
        with self.assertRaisesRegex(ValueError, "deductible must be one of"):
            quote(1, ["email"], [], 1000, 0, 0, r)

    def test_bad_tables(self):
        with open(SAMPLE, encoding="utf-8") as fh:
            good = json.load(fh)
        for change, msg in (
            ({"base_rate": 0}, "base_rate"),
            ({"base_rate": "x"}, "not a number"),
            ({"guardrail_credits": {"sandbox": 1.5}}, "guardrail_credits.sandbox"),
            ({"action_factors": {"email": -1}}, "action_factors.email"),
            ({"deductible_factors": {"10.5": 1}}, "whole amount"),
            ({"carrier": " "}, "must not be empty"),
        ):
            with self.assertRaisesRegex(ValueError, msg):
                from_dict({**good, **change})
        with self.assertRaisesRegex(ValueError, "missing"):
            from_dict({"carrier": "x"})

    def test_csv_table(self):
        rows = [
            "table,key,value",
            "setting,carrier,CSV Mutual",
            "setting,version,v1",
            "setting,base_rate,0.01",
            "action_factors,email,1",
            "guardrail_credits,audit_log,0.1",
            "deductible_factors,1000,0.9",
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "rates.csv")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("\n".join(rows) + "\n")
            r = load(path)
            self.assertEqual((r.carrier, r.deductible_factors), ("CSV Mutual", {1000: 0.9}))
            with open(path, "a", encoding="utf-8") as fh:
                fh.write("surcharges,x,1\n")
            with self.assertRaisesRegex(ValueError, "line 8"):
                load(path)


class DisclaimerTests(unittest.TestCase):
    def test_every_output_says_what_it_is(self):
        code, out = cli("--rates", SAMPLE, "quote", "--spend-limit", "100", "--actions", "email", "--limit", "50000")
        self.assertEqual(code, 0, out)
        self.assertIn("Indicative annual premium", out)
        self.assertIn("not an offer, binder or contract of insurance", out)
        with tempfile.TemporaryDirectory() as tmp:
            book = os.path.join(tmp, "b.json")
            code, out = cli(
                "--book",
                book,
                "--rates",
                SAMPLE,
                "bind",
                "--holder",
                "acme",
                "--agent",
                "ap",
                "--spend-limit",
                "100",
                "--actions",
                "email",
                "--limit",
                "50000",
            )
            self.assertIn("rated on Example Mutual", out)
            self.assertIn("not an offer", out)
            code, out = cli("--book", book, "claim", "POL-0001", "--type", "erroneous_communication", "--loss", "5000")
            self.assertIn("(recommendation)", out)
            self.assertIn("the insurer's claims team makes the decision", out)
        code, out = cli("rates-check", SAMPLE)
        self.assertIn("browser_use x1.35", out)


if __name__ == "__main__":
    unittest.main()
