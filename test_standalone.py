"""Standalone adversarial unit tests for macr-gate-48e-lite (zero sovereign_core imports)."""

from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import macr_gate_48e_lite as mg


class MacrGateLiteTests(unittest.TestCase):
    def test_zero_sovereign_core_imports_and_zero_cdn_docs(self) -> None:
        src = (HERE / "macr_gate_48e_lite.py").read_text(encoding="utf-8")
        self.assertNotIn("import sovereign_core", src)
        self.assertNotIn("from sovereign_core", src)
        html_doc = (HERE / "docs" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("cdn.jsdelivr", html_doc)
        self.assertNotIn("unpkg.com", html_doc)
        self.assertNotIn("fonts.googleapis", html_doc)
        self.assertEqual(mg.get_statutory_min_macr_pct("48E", "EST", 2027), Decimal("60.00"))
        self.assertEqual(mg.get_statutory_min_macr_pct("45X", "BATTERY", 2028), Decimal("70.00"))

    def test_examples_pass_and_fail_closed(self) -> None:
        pass_pkg = json.loads((HERE / "examples" / "est_2027_pass.json").read_text(encoding="utf-8"))
        rep_ok = mg.audit_macr_package(pass_pkg)
        self.assertTrue(rep_ok["macr_pass"], rep_ok["blockers"])
        self.assertEqual(rep_ok["exit_code"], 0)
        self.assertEqual(rep_ok["computed_macr_pct"], "67.00")

        cliff_pkg = json.loads((HERE / "examples" / "est_2027_fail_cliff.json").read_text(encoding="utf-8"))
        rep_cliff = mg.audit_macr_package(cliff_pkg)
        self.assertFalse(rep_cliff["macr_pass"])
        self.assertEqual(rep_cliff["exit_code"], 2)
        self.assertIn("MACR_BELOW_STATUTORY_THRESHOLD", " | ".join(rep_cliff["blockers"]))

        fie_pkg = json.loads((HERE / "examples" / "est_2027_fail_fie_transshipment.json").read_text(encoding="utf-8"))
        rep_fie = mg.audit_macr_package(fie_pkg)
        self.assertFalse(rep_fie["macr_pass"])
        jb = " | ".join(rep_fie["blockers"])
        self.assertIn("OBBBA_FIE_SINGLE_SFE_EQUITY_GE_25PCT", jb)
        self.assertIn("CBP_MID_COUNTRY_MISMATCH_TRANSSHIPMENT_FLAG", jb)

        sec45x_pkg = json.loads((HERE / "examples" / "sec45x_battery_2027_pass.json").read_text(encoding="utf-8"))
        rep_45x = mg.audit_macr_package(sec45x_pkg)
        self.assertTrue(rep_45x["macr_pass"], rep_45x["blockers"])
        self.assertEqual(rep_45x["computed_macr_pct"], "68.00")

        loaded_csv = mg.load_mpc_items_from_csv(HERE / "examples" / "est_bom_pass.csv")
        rep_csv = mg.audit_macr_package(pass_pkg, mpc_items_override=loaded_csv)
        self.assertTrue(rep_csv["macr_pass"], rep_csv["blockers"])

    def test_cli_exit_codes(self) -> None:
        p_ok = subprocess.run(
            [sys.executable, str(HERE / "macr_gate_48e_lite.py"), "--package", str(HERE / "examples" / "est_2027_pass.json"), "--format", "json"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(p_ok.returncode, 0, p_ok.stderr)
        p_fail = subprocess.run(
            [sys.executable, str(HERE / "macr_gate_48e_lite.py"), "--package", str(HERE / "examples" / "est_2027_fail_cliff.json"), "--format", "json"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(p_fail.returncode, 2)


if __name__ == "__main__":
    unittest.main()
