#!/usr/bin/env python3
"""Run AquaTap's local and CI checks without signing or flashing a device."""

import argparse
import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


REPO = Path(__file__).resolve().parents[1]
EXPECTED_SUITES = {"aquatap.fota.fw_policy", "aquatap.alert"}


def validate_twister_report(path):
    """A successful process with skipped/missing suites is not a passing check."""
    report = json.loads(Path(path).read_text(encoding="utf-8"))
    suites = report.get("testsuites", [])
    for name in sorted(EXPECTED_SUITES):
        matches = [suite for suite in suites if suite.get("name") == name]
        if len(matches) != 1:
            raise ValueError(f"Expected exactly one result for {name}")
        suite = matches[0]
        cases = suite.get("testcases", [])
        if suite.get("status") != "passed" or not cases:
            raise ValueError(f"{name} did not execute successfully")
        if any(case.get("status") != "passed" for case in cases):
            raise ValueError(f"{name} contains an unsuccessful or skipped test")


def run_command(command, *, cwd=REPO, env=None, log_path, timeout=1200):
    print("Running: " + subprocess.list2cmdline([str(arg) for arg in command]), flush=True)
    with log_path.open("w", encoding="utf-8") as log:
        result = subprocess.run(command, cwd=cwd, env=env, stdout=log,
                                stderr=subprocess.STDOUT, timeout=timeout)
    print(log_path.read_text(encoding="utf-8", errors="replace"), flush=True)
    if result.returncode:
        raise RuntimeError(f"Check failed (exit {result.returncode}); see {log_path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zephyr", action="store_true",
                        help="also run both C suites with Zephyr Twister")
    parser.add_argument("--zephyr-base", type=Path,
                        help="Zephyr source directory; defaults to ZEPHYR_BASE")
    parser.add_argument("--twister-outdir", type=Path,
                        help="optional short build path for Windows checkouts")
    parser.add_argument("--platform", default="qemu_cortex_m3",
                        choices=("qemu_cortex_m3", "native_sim/native/64"))
    args = parser.parse_args()

    # A separate directory per run preserves earlier evidence and avoids deleting
    # somebody else's build output. Everything stays under ignored build/.
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    output_root = REPO / "build" / "checks"
    output_root.mkdir(parents=True, exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix=stamp + "-", dir=output_root))
    summary = {"started_at": stamp, "status": "failed", "steps": []}
    try:
        revision = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO,
                                  capture_output=True, text=True, check=True)
        summary["commit"] = revision.stdout.strip()
        status = subprocess.run(["git", "status", "--porcelain"], cwd=REPO,
                                capture_output=True, text=True, check=True)
        summary["dirty"] = bool(status.stdout.strip())
        run_command(["git", "diff", "--check", "HEAD"], log_path=output / "whitespace.log")
        summary["steps"].append("whitespace")

        # Import from the source tree exactly as the existing tests expect.
        # Discovery is checked explicitly so an empty test directory cannot pass.
        fota = REPO / "aquatap_ble" / "fota"
        sys.path.insert(0, str(fota))
        suite = unittest.TestSuite()
        for directory in (fota / "tests", REPO / "tools" / "tests"):
            discovered = unittest.TestLoader().discover(str(directory))
            if discovered.countTestCases() == 0:
                raise RuntimeError(f"No Python tests were discovered in {directory}")
            suite.addTests(discovered)
        count = suite.countTestCases()
        if count == 0:
            raise RuntimeError("No Python diagnostics tests were discovered")
        with (output / "python-tests.log").open("w", encoding="utf-8") as log:
            result = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
        print((output / "python-tests.log").read_text(encoding="utf-8"), flush=True)
        if not result.wasSuccessful():
            raise RuntimeError("Python diagnostics tests failed")
        summary["python_test_count"] = count
        summary["steps"].append("python-diagnostics")

        if args.zephyr:
            base_value = args.zephyr_base or os.environ.get("ZEPHYR_BASE")
            if not base_value:
                raise ValueError("--zephyr requires --zephyr-base or ZEPHYR_BASE")
            base = Path(base_value).resolve()
            twister = base / "scripts" / "twister"
            if not twister.is_file():
                raise ValueError(f"Zephyr Twister was not found: {twister}")
            environment = os.environ.copy()
            environment["ZEPHYR_BASE"] = base.as_posix()
            twister_output = (args.twister_outdir or output / "twister").resolve()
            summary["twister_output"] = str(twister_output)
            run_command([
                sys.executable, str(twister),
                "-T", str(REPO / "aquatap_ble" / "tests"),
                "-T", str(REPO / "firmware" / "tests"),
                "-p", args.platform, "--inline-logs", "--no-detailed-test-id",
                "--outdir", str(twister_output),
            ], env=environment, log_path=output / "twister.log")
            validate_twister_report(twister_output / "twister.json")
            summary["platform"] = args.platform
            summary["steps"].append("zephyr-policy-tests")

        summary["status"] = "passed"
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        summary["error"] = str(error)
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    finally:
        (output / "summary.json").write_text(
            json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        print(f"Check evidence: {output}", flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
