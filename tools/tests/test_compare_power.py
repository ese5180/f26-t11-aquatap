"""Synthetic CSV fixtures verify math/error handling, not hardware power savings."""
import tempfile
import contextlib
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from compare_power import compare_captures, summarize_capture, main


class PowerComparisonTests(unittest.TestCase):
    def summarize(self, rows, **options):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "power.csv"
            path.write_text("Timestamp(ms),Current(uA)\n" + "\n".join(rows), encoding="utf-8")
            return summarize_capture(path, voltage=5, **options)

    def test_constant_current_charge_and_energy(self):
        result = self.summarize(["0,1000", "30000,1000"])
        self.assertAlmostEqual(result["average_uA"], 1000)
        self.assertAlmostEqual(result["charge_uAh"], 1000 / 120)
        self.assertAlmostEqual(result["energy_mWh"], 5 * 1000 / 120 / 1000)
        self.assertEqual(result["duration_s"], 30)

    def test_irregular_samples_are_time_weighted(self):
        result = self.summarize(["0,0", "10000,1000", "30000,1000"])
        self.assertAlmostEqual(result["average_uA"], 25000 / 30)

    def test_window_endpoints_are_interpolated(self):
        result = self.summarize(["0,0", "100000,1000"], start_s=25, duration_s=50)
        self.assertAlmostEqual(result["average_uA"], 500)
        self.assertAlmostEqual(result["peak_uA"], 750)

    def test_accepts_negative_noise_but_not_nonpositive_mean(self):
        result = self.summarize(["0,-1", "15000,10", "30000,10"])
        self.assertGreater(result["average_uA"], 0)
        with self.assertRaisesRegex(ValueError, "positive mean"):
            compare_captures({"average_uA": 0}, result)

    def test_rejects_missing_columns(self):
        with self.assertRaisesRegex(ValueError, "CSV needs"):
            self.summarize(["0,10", "30000,10"], current_column="wrong")

    def test_rejects_unordered_and_duplicate_timestamps(self):
        for rows in (["1,10", "0,10"], ["0,10", "0,10"]):
            with self.subTest(rows=rows), self.assertRaisesRegex(ValueError, "strictly increasing"):
                self.summarize(rows)

    def test_rejects_nonfinite_input(self):
        for row in ("30000,nan", "inf,10"):
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, "finite"):
                self.summarize(["0,10", row])

    def test_requires_complete_and_sufficient_window(self):
        with self.assertRaisesRegex(ValueError, "at least"):
            self.summarize(["0,10", "1000,10"])
        with self.assertRaisesRegex(ValueError, "entire requested"):
            self.summarize(["0,10", "30000,10"], duration_s=60)

    def test_units_can_be_selected_explicitly(self):
        result = self.summarize(["0,1", "30,1"], time_unit="s", current_unit="mA")
        self.assertAlmostEqual(result["average_uA"], 1000)

    def test_reduction_and_target(self):
        baseline = {"duration_s": 60, "average_uA": 1000}
        optimized = {"duration_s": 60, "average_uA": 500}
        self.assertTrue(compare_captures(baseline, optimized, min_reduction_percent=50)["passed"])
        self.assertFalse(compare_captures(baseline, optimized, min_reduction_percent=51)["passed"])
        self.assertFalse(compare_captures(baseline, baseline)["passed"])

    def test_mismatched_windows_fail(self):
        report = compare_captures({"duration_s": 60, "average_uA": 1000},
                                  {"duration_s": 30, "average_uA": 500})
        self.assertFalse(report["passed"])

    def test_rejects_invalid_voltage_and_window(self):
        for options in ({"start_s": -1}, {"duration_s": 0}, {"min_duration_s": float("nan")}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.summarize(["0,10", "30000,10"], **options)

    def test_cli_writes_report_with_raw_capture_hashes(self):
        with tempfile.TemporaryDirectory() as directory:
            baseline, optimized, report = (Path(directory) / name for name in ("a.csv", "b.csv", "report.json"))
            baseline.write_text("Timestamp(ms),Current(uA)\n0,1000\n70000,1000\n")
            optimized.write_text("Timestamp(ms),Current(uA)\n0,500\n70000,500\n")
            arguments = ["compare_power.py", str(baseline), str(optimized), "--voltage", "5",
                         "--start-s", "5", "--duration-s", "60", "--report", str(report)]
            with patch("sys.argv", arguments), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(), 0)
            saved = json.loads(report.read_text())
            self.assertTrue(saved["passed"])
            self.assertEqual(len(saved["baseline"]["sha256"]), 64)
            self.assertAlmostEqual(saved["reduction_percent"], 50)

    def test_cli_cannot_overwrite_a_raw_capture(self):
        with tempfile.TemporaryDirectory() as directory:
            capture = Path(directory) / "raw.csv"
            capture.write_text("original raw capture")
            arguments = ["compare_power.py", str(capture), str(capture), "--voltage", "5",
                         "--report", str(capture)]
            with patch("sys.argv", arguments), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(), 2)
            self.assertEqual(capture.read_text(), "original raw capture")
