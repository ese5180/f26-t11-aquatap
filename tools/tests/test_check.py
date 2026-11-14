"""Regression tests for CI refusing missing, filtered, or unexecuted suites."""

import json
from pathlib import Path
import tempfile
import unittest

from check import EXPECTED_SUITES, validate_twister_report


class TwisterReportTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "twister.json"
        self.suites = [
            {"name": name, "status": "passed",
             "testcases": [{"identifier": name + ".test", "status": "passed"}]}
            for name in sorted(EXPECTED_SUITES)
        ]

    def validate(self):
        self.path.write_text(json.dumps({"testsuites": self.suites}), encoding="utf-8")
        validate_twister_report(self.path)

    def test_accepts_both_executed_suites(self):
        self.validate()

    def test_rejects_missing_suite(self):
        self.suites.pop()
        with self.assertRaisesRegex(ValueError, "exactly one result"):
            self.validate()

    def test_rejects_duplicate_suite(self):
        self.suites.append(self.suites[0])
        with self.assertRaisesRegex(ValueError, "exactly one result"):
            self.validate()

    def test_rejects_filtered_skipped_and_failed_suite(self):
        for status in ("filtered", "skipped", "failed", "error", None):
            with self.subTest(status=status):
                self.suites[0]["status"] = status
                with self.assertRaisesRegex(ValueError, "did not execute"):
                    self.validate()

    def test_rejects_empty_testcases(self):
        self.suites[0]["testcases"] = []
        with self.assertRaisesRegex(ValueError, "did not execute"):
            self.validate()

    def test_rejects_unsuccessful_or_missing_testcase_status(self):
        for status in ("skipped", "failed", "blocked", None):
            with self.subTest(status=status):
                self.suites[0]["testcases"][0]["status"] = status
                with self.assertRaisesRegex(ValueError, "unsuccessful or skipped"):
                    self.validate()
