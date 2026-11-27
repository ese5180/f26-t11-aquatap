#!/usr/bin/env python3
"""Compare real PPK2 CSV exports using time-weighted current and energy.

This validates a numerical comparison, not DUT identity, firmware behavior or
use of Hapimatic. Preserve raw captures and separate functional evidence.
"""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import sys

TIME_SCALE = {"s": 1.0, "ms": 1e-3, "us": 1e-6, "ns": 1e-9}
CURRENT_SCALE = {"A": 1.0, "mA": 1e-3, "uA": 1e-6, "nA": 1e-9}


def summarize_capture(path, *, voltage, time_column="Timestamp(ms)",
                      current_column="Current(uA)", time_unit="ms", current_unit="uA",
                      start_s=0, duration_s=None, min_duration_s=30):
    if not math.isfinite(voltage) or voltage <= 0:
        raise ValueError("Supply voltage must be finite and positive")
    if not math.isfinite(start_s) or start_s < 0 or not math.isfinite(min_duration_s) or min_duration_s <= 0:
        raise ValueError("Start must be nonnegative and minimum duration positive")
    if duration_s is not None and (not math.isfinite(duration_s) or duration_s <= 0):
        raise ValueError("Duration must be finite and positive")
    charge = elapsed = 0.0
    peak, minimum, max_gap = -math.inf, math.inf, 0.0
    previous = None
    begin = end = None
    segments = 0
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames or []
        if time_column not in fields or current_column not in fields:
            raise ValueError(f"CSV needs {time_column!r} and {current_column!r}; found {fields}. "
                             "Set --time-column/--current-column to the actual headers.")
        for row in reader:
            timestamp = float(row[time_column]) * TIME_SCALE[time_unit]
            current = float(row[current_column]) * CURRENT_SCALE[current_unit]
            if not math.isfinite(timestamp) or not math.isfinite(current):
                raise ValueError("Timestamps and current must be finite")
            if previous is None:
                begin = timestamp + start_s
                end = None if duration_s is None else begin + duration_s
            else:
                last_t, last_i = previous
                gap = timestamp - last_t
                if gap <= 0:
                    raise ValueError("Timestamps must be strictly increasing")
                left, right = max(last_t, begin), timestamp if end is None else min(timestamp, end)
                if right > left:
                    first_i = last_i + (current - last_i) * (left - last_t) / gap
                    final_i = last_i + (current - last_i) * (right - last_t) / gap
                    charge += (first_i + final_i) * 0.5 * (right - left)
                    elapsed += right - left
                    peak, minimum = max(peak, first_i, final_i), min(minimum, first_i, final_i)
                    max_gap = max(max_gap, gap)
                    segments += 1
                if end is not None and timestamp >= end:
                    break
            previous = (timestamp, current)
    if elapsed < min_duration_s - 1e-9:
        raise ValueError(f"Selected window is only {elapsed:g}s; need at least {min_duration_s:g}s")
    if duration_s is not None and not math.isclose(elapsed, duration_s, rel_tol=1e-8, abs_tol=1e-8):
        raise ValueError("Capture does not cover the entire requested window")
    return {"capture": str(path), "start_s": start_s, "duration_s": elapsed,
            "integrated_segments": segments, "max_sample_gap_s": max_gap,
            "average_uA": charge / elapsed * 1e6, "peak_uA": peak * 1e6,
            "minimum_uA": minimum * 1e6, "charge_uAh": charge / 0.0036,
            "average_mW": voltage * charge / elapsed * 1000,
            "energy_mWh": voltage * charge / 3.6}


def compare_captures(baseline, optimized, *, min_reduction_percent=0):
    if not math.isfinite(min_reduction_percent) or not 0 <= min_reduction_percent <= 100:
        raise ValueError("Reduction target must be between 0 and 100 percent")
    if baseline["average_uA"] <= 0 or optimized["average_uA"] <= 0:
        raise ValueError("Both captures need positive mean current; verify DUT power/wiring")
    errors = []
    if not math.isclose(baseline["duration_s"], optimized["duration_s"], rel_tol=0.01):
        errors.append("Capture windows differ by more than 1%; select a common --duration-s")
    reduction = 100 * (1 - optimized["average_uA"] / baseline["average_uA"])
    if reduction <= 0 or reduction < min_reduction_percent:
        errors.append("Measured average current did not meet the reduction target")
    return {"passed": not errors, "errors": errors, "reduction_percent": reduction,
            "minimum_reduction_percent": min_reduction_percent,
            "baseline": baseline, "optimized": optimized,
            "scope": "Current/energy comparison only; retain hardware, mode and functional evidence"}


def file_hash(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("optimized", type=Path)
    parser.add_argument("--voltage", type=float, required=True, help="actual constant DUT supply voltage")
    parser.add_argument("--time-column", default="Timestamp(ms)")
    parser.add_argument("--current-column", default="Current(uA)")
    parser.add_argument("--time-unit", choices=TIME_SCALE, default="ms")
    parser.add_argument("--current-unit", choices=CURRENT_SCALE, default="uA")
    parser.add_argument("--start-s", type=float, default=0, help="offset from first CSV sample")
    parser.add_argument("--duration-s", type=float, help="same complete window from each export")
    parser.add_argument("--min-duration-s", type=float, default=30)
    parser.add_argument("--min-reduction-percent", type=float, default=0)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.report.resolve() in (args.baseline.resolve(), args.optimized.resolve()):
            raise ValueError("The report must not overwrite either raw capture")
        options = {name: getattr(args, name) for name in (
            "voltage", "time_column", "current_column", "time_unit", "current_unit",
            "start_s", "duration_s", "min_duration_s")}
        baseline = summarize_capture(args.baseline, **options)
        optimized = summarize_capture(args.optimized, **options)
        report = compare_captures(baseline, optimized, min_reduction_percent=args.min_reduction_percent)
        report.update(supply_voltage_V=args.voltage, csv_settings=options)
        for capture, path in ((baseline, args.baseline), (optimized, args.optimized)):
            capture["sha256"] = file_hash(path)
        args.report.parent.mkdir(parents=True, exist_ok=True)
        output = json.dumps(report, indent=2, allow_nan=False) + "\n"
        args.report.write_text(output, encoding="utf-8")
        print(output, end="")
        return 0 if report["passed"] else 1
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Power comparison failed: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
