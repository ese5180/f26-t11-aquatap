#!/usr/bin/env python3
"""Firmware <-> dashboard BLE contract, plus the dashboard's own unit tests.

1. Rebuilds and runs the native wire-format tests, which write golden vectors
   from the firmware's own encoders (build/swim_packets-tests/vectors.json).
2. Optionally checks that a deployed or packaged copy of the dashboard still
   carries the same protocol.mjs (--dashboard, or the AQUATAP_DASHBOARD
   environment variable).
3. Runs tools/dashboard_contract.test.mjs with Node.js: the dashboard's
   tools/dashboard/protocol.mjs decodes the firmware's bytes, and every command
   it can send is one the firmware parser accepts.
4. Runs the dashboard's unit tests (tools/dashboard/tests/*.test.mjs): zone
   rules, the Bluetooth client against a simulated pod, the zone editor model.

Needs a native C compiler (as tools/test_swim.py) and Node.js 18 or newer.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

REPO = Path(__file__).resolve().parents[1]
DASHBOARD = REPO / "tools" / "dashboard"
PROTOCOL = DASHBOARD / "protocol.mjs"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cc", default=os.environ.get("CC", "gcc"))
    parser.add_argument("--node", default="node")
    parser.add_argument("--dashboard", type=Path, default=os.environ.get("AQUATAP_DASHBOARD"),
                        help="a deployed or packaged dashboard folder containing protocol.mjs "
                             "or dist/protocol.mjs, to check against tools/dashboard")
    parser.add_argument("--skip-c", action="store_true",
                        help="reuse existing vectors (e.g. produced under WSL)")
    parser.add_argument("--contract-only", action="store_true",
                        help="skip the dashboard unit tests (step 4)")
    args = parser.parse_args()

    if not args.skip_c:
        result = subprocess.run([sys.executable, str(REPO / "tools" / "test_swim_packets.py"),
                                 "--cc", args.cc], cwd=REPO)
        if result.returncode:
            return result.returncode

    if args.dashboard:
        folder = Path(args.dashboard)
        copy = next((p for p in (folder / "protocol.mjs", folder / "dist" / "protocol.mjs") if p.is_file()), None)
        if copy is None:
            print(f"dashboard protocol not found in {folder} (protocol.mjs or dist/protocol.mjs)", file=sys.stderr)
            return 1
        if sha256(copy) != sha256(PROTOCOL):
            print(f"DRIFT: {copy} differs from {PROTOCOL}.\n"
                  "Redeploy the dashboard from tools/dashboard, or change both ends "
                  "together with a new format version.", file=sys.stderr)
            return 1
        print(f"dashboard copy matches tools/dashboard/protocol.mjs ({sha256(copy)[:16]})")

    node = shutil.which(args.node)
    if node is None:
        print("Node.js not found; install it or pass --node", file=sys.stderr)
        return 1
    env = dict(os.environ)
    env.setdefault("AQUATAP_VECTORS", str(REPO / "build" / "swim_packets-tests" / "vectors.json"))
    result = subprocess.run([node, "--test", str(REPO / "tools" / "dashboard_contract.test.mjs")],
                            cwd=REPO, env=env)
    if result.returncode or args.contract_only:
        return result.returncode

    tests = sorted(str(p) for p in (DASHBOARD / "tests").glob("*.test.mjs"))
    if not tests:
        print("no dashboard unit tests found in tools/dashboard/tests", file=sys.stderr)
        return 1
    return subprocess.run([node, "--test", *tests], cwd=REPO).returncode


if __name__ == "__main__":
    raise SystemExit(main())
