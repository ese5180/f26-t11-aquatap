#!/usr/bin/env python3
"""Check Saleae digital CSV timing for the AquaTap IMU bench profile.

This checks instrumented GPIO timing, not physical acceleration accuracy or
the provenance of a capture. No example/synthetic trace is checkoff evidence.
"""
import argparse
import bisect
import csv
import json
import math
from pathlib import Path
import statistics
import sys


def load_capture(path, sample_column="Channel 0", event_column="Channel 1",
                 fault_column="Channel 2"):
    with Path(path).open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames or []
        time_column = next((key for key in fields
                            if "".join(c for c in key.lower() if c.isalnum()) in
                            ("times", "time", "timesec", "timeseconds")), None)
        if time_column is None:
            raise ValueError("CSV needs a time column in seconds, such as 'Time [s]'")
        columns = (sample_column, event_column, fault_column)
        if any(column not in fields for column in columns):
            raise ValueError(f"Required channels {columns}; CSV contains {fields}")
        rows = []
        previous = -math.inf
        for row in reader:
            timestamp = float(row[time_column])
            levels = tuple(int(row[column]) for column in columns)
            if not math.isfinite(timestamp) or timestamp < previous:
                raise ValueError("Capture timestamps must be finite and ordered")
            if any(level not in (0, 1) for level in levels):
                raise ValueError("Digital channel levels must be 0 or 1")
            rows.append((timestamp, *levels))
            previous = timestamp
    if not rows:
        raise ValueError("Capture is empty")
    return rows


def edges(rows, channel):
    rising, falling, widths = [], [], []
    previous = rows[0][channel]
    begin = None  # Ignore a pulse already high at the start of the capture.
    for row in rows[1:]:
        current = row[channel]
        if current != previous:
            if current:
                rising.append(row[0])
                begin = row[0]
            else:
                falling.append(row[0])
                if begin is not None:
                    widths.append(row[0] - begin)
                    begin = None
        previous = current
    return rising, falling, widths


def analyze_capture(rows, *, expect_events="some", sample_ms=20,
                    hold_ms=250, cooldown_ms=500):
    sample_rises, sample_falls, read_widths = edges(rows, 1)
    event_rises, _, event_widths = edges(rows, 2)
    errors = []
    report = {"sample_count": len(sample_rises), "event_count": len(event_rises),
              "scope": "GPIO timing; sensor values/configuration need separate UART evidence"}
    if any(row[3] for row in rows):
        errors.append("Fault marker was high; capture only after initialization settles")
    if len(sample_rises) < 20 or not read_widths:
        errors.append("Need at least 20 sample pulses and complete read pulses")
    else:
        periods = [(b - a) * 1000 for a, b in zip(sample_rises, sample_rises[1:])]
        median = statistics.median(periods)
        p95 = sorted(periods)[math.ceil(0.95 * len(periods)) - 1]
        report.update(median_sample_ms=median, p95_sample_ms=p95,
                      max_read_ms=max(read_widths) * 1000)
        if not sample_ms * 0.9 <= median <= sample_ms * 1.1 or p95 > sample_ms * 1.5:
            errors.append("Sampling interval is outside the configured timing target")
        if max(read_widths) > 0.010:
            errors.append("Acquisition pulse exceeds 10 ms")
    if expect_events == "none" and (event_rises or any(row[2] for row in rows)):
        errors.append("Unexpected motion output in stationary capture")
    if expect_events == "some":
        if not event_rises or not event_widths:
            errors.append("Moving capture needs at least one complete motion pulse")
        if any(not hold_ms - 1 <= width * 1000 <= hold_ms + sample_ms + 10
               for width in event_widths):
            errors.append("Motion pulse hold time is outside the target (1 ms clock tolerance)")
        separations = [(b - a) * 1000 for a, b in zip(event_rises, event_rises[1:])]
        if any(interval < cooldown_ms - 1 for interval in separations):
            errors.append("Events violate cooldown (1 ms clock tolerance)")
        latencies = []
        for event in event_rises:
            index = bisect.bisect_right(sample_falls, event) - 1
            if index < 0:
                errors.append("Motion edge has no preceding completed sample")
            else:
                latencies.append((event - sample_falls[index]) * 1000)
        if latencies:
            report["max_read_to_event_ms"] = max(latencies)
            if max(latencies) > 2:
                errors.append("Read-complete to motion-output latency exceeds 2 ms")
        report["motion_pulse_ms"] = [width * 1000 for width in event_widths]
    report.update(passed=not errors, errors=errors)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--sample-column", default="Channel 0")
    parser.add_argument("--event-column", default="Channel 1")
    parser.add_argument("--fault-column", default="Channel 2")
    parser.add_argument("--expect-events", choices=("some", "none"), default="some")
    parser.add_argument("--sample-ms", type=int, default=20)
    parser.add_argument("--hold-ms", type=int, default=250)
    parser.add_argument("--cooldown-ms", type=int, default=500)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.sample_ms <= 0 or args.hold_ms <= 0 or args.cooldown_ms < args.hold_ms:
        parser.error("Timing values must be positive and cooldown must cover hold time")
    try:
        rows = load_capture(args.capture, args.sample_column, args.event_column, args.fault_column)
        report = analyze_capture(rows, expect_events=args.expect_events,
                                 sample_ms=args.sample_ms, hold_ms=args.hold_ms,
                                 cooldown_ms=args.cooldown_ms)
        report["capture"] = str(args.capture)
        text = json.dumps(report, indent=2) + "\n"
        print(text, end="")
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(text, encoding="utf-8")
        return 0 if report["passed"] else 1
    except (OSError, ValueError, KeyError) as error:
        print(f"Capture validation failed: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
