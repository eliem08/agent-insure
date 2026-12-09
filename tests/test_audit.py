"""The insurability audit sold to agent builders."""

import contextlib
import io
import json
import os
import tempfile
import unittest

from agent_insure.__main__ import main
from agent_insure.audit import audit
from agent_insure.core import quote

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROFILE = os.path.join(HERE, "examples", "agent-profile.json")


class AuditTests(unittest.TestCase):
    def doc(self, **kw):
        with open(PROFILE, encoding="utf-8") as fh:
            return {**json.load(fh), **kw}

    def test_gaps_ranked_by_real_premium_effect(self):
        a = audit(self.doc())
        self.assertEqual(a["premium"], quote(10000, ["payments", "email"], ["audit_log"], 250000).annual_premium)
        self.assertEqual(a["gaps"][0]["guardrail"], "human_approval")
        saves = [g["saves"] for g in a["gaps"]]
        self.assertEqual(saves, sorted(saves, reverse=True))
        with_top = quote(10000, ["payments", "email"], ["audit_log", "human_approval"], 250000).annual_premium
        self.assertAlmostEqual(a["gaps"][0]["saves"], a["premium"] - with_top, places=2)
        self.assertEqual(a["worst_single_run"], 10000)

    def test_controls_and_exposure(self):
        a = audit(self.doc(controls={"approval_threshold": 50000}))  # a threshold above the cap protects nothing
        self.assertFalse(next(c for c in a["checks"] if c["control"] == "approval_threshold")["ok"])
        safer = audit(
            self.doc(guardrails=["audit_log", "human_approval", "spend_caps", "rollback", "sandbox"], actions=["email"])
        )
        self.assertLess(safer["exposure"], a["exposure"])
        self.assertEqual(safer["gaps"], [])
        self.assertEqual(safer["worst_single_run"], 0)
        with self.assertRaises(ValueError):
            audit(self.doc(limit=0))

    def test_cli_and_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_file = os.path.join(tmp, "audit.html")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(main(["audit", PROFILE, "--out", out_file]), 0)
            self.assertIn("not insurance or advice", out.getvalue())
            with open(out_file, encoding="utf-8") as fh:
                page = fh.read()
            self.assertIn("Insurability audit: AP bot", page)
            self.assertIn("not insurance", page)


if __name__ == "__main__":
    unittest.main()
