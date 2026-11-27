"""Synthetic traces test the analyzer, never serve as hardware evidence."""
import tempfile
from pathlib import Path
import unittest

from verify_imu_capture import analyze_capture, load_capture


def trace(*, period=0.020, width=0.001, motion=True, latency=0.0005, fault=False, hold=0.260):
    changes = []
    for index in range(1, 201):
        changes.extend(((index * period, 1, 1), (index * period + width, 1, 0)))
    if motion:
        changes.extend(((period + width + latency, 2, 1),
                        (period + width + latency + hold, 2, 0)))
    if fault:
        changes.append((1.0, 3, 1))
    levels = [0, 0, 0]
    rows = [(0.0, *levels)]
    for timestamp, channel, value in sorted(changes):
        levels[channel - 1] = value
        rows.append((timestamp, *levels))
    return rows


class ImuCaptureTests(unittest.TestCase):
    def test_accepts_complete_motion_capture(self):
        result = analyze_capture(trace())
        self.assertTrue(result["passed"], result["errors"])
        self.assertEqual(result["event_count"], 1)

    def test_stationary_capture_requires_no_events(self):
        self.assertTrue(analyze_capture(trace(motion=False), expect_events="none")["passed"])
        self.assertFalse(analyze_capture(trace(), expect_events="none")["passed"])

    def test_moving_capture_cannot_pass_without_an_event(self):
        self.assertFalse(analyze_capture(trace(motion=False))["passed"])

    def test_rejects_fault_marker(self):
        self.assertFalse(analyze_capture(trace(fault=True))["passed"])

    def test_rejects_slow_sampling(self):
        self.assertFalse(analyze_capture(trace(period=0.050))["passed"])

    def test_rejects_slow_acquisition(self):
        self.assertFalse(analyze_capture(trace(width=0.012))["passed"])

    def test_rejects_slow_event_response(self):
        self.assertFalse(analyze_capture(trace(latency=0.005))["passed"])

    def test_rejects_short_motion_pulse(self):
        self.assertFalse(analyze_capture(trace(hold=0.050))["passed"])

    def test_rejects_cooldown_violation(self):
        rows = trace(motion=False)
        changes = [(row[0], 1, row[1]) for row in rows]
        changes += [(0.0215, 2, 1), (0.2815, 2, 0), (0.4215, 2, 1), (0.6815, 2, 0)]
        levels = [0, 0, 0]
        merged = []
        for timestamp, channel, level in sorted(changes):
            levels[channel - 1] = level
            merged.append((timestamp, *levels))
        result = analyze_capture(merged)
        self.assertTrue(any("cooldown" in error for error in result["errors"]))

    def test_csv_rejects_reversed_timestamps_and_missing_channels(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "capture.csv"
            path.write_text("Time [s],Channel 0,Channel 1,Channel 2\n1,0,0,0\n0,1,0,0\n")
            with self.assertRaisesRegex(ValueError, "ordered"):
                load_capture(path)
            path.write_text("Time [s],wrong\n0,0\n")
            with self.assertRaisesRegex(ValueError, "Required channels"):
                load_capture(path)
