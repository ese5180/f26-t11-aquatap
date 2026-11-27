#!/usr/bin/env python3
"""Firmware <-> dashboard BLE contract.

1. Rebuilds and runs the native wire-format tests, which write golden vectors
   from the firmware's own encoders (build/swim_packets-tests/vectors.json).
2. Checks that tools/dashboard/protocol.mjs is byte-identical to the live
   dashboard source, when that source is available (--dashboard, or the
   AQUATAP_DASHBOARD environment variable).
3. Runs tools/dashboard_contract.test.mjs with Node.js.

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
VENDORED = REPO / "tools" / "dashboard" / "protocol.mjs"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cc", default=os.environ.get("CC", "gcc"))
    parser.add_argument("--node", default="node")
    parser.add_argument("--dashboard", type=Path, default=os.environ.get("AQUATAP_DASHBOARD"),
                        help="dashboard folder containing dist/protocol.mjs")
    parser.add_argument("--skip-c", action="store_true",
                        help="reuse existing vectors (e.g. produced under WSL)")
    args = parser.parse_args()

    if not args.skip_c:
        result = subprocess.run([sys.executable, str(REPO / "tools" / "test_swim_packets.py"),
                                 "--cc", args.cc], cwd=REPO)
        if result.returncode:
            return result.returncode

    if args.dashboard:
        live = Path(args.dashboard) / "dist" / "protocol.mjs"
        if not live.is_file():
            print(f"dashboard protocol not found: {live}", file=sys.stderr)
            return 1
        if sha256(live) != sha256(VENDORED):
            print(f"DRIFT: {live} differs from {VENDORED}.\n"
                  "Copy the dashboard's protocol.mjs into tools/dashboard/ and rerun, "
                  "or change both ends together with a new format version.", file=sys.stderr)
            return 1
        print(f"dashboard protocol matches the vendored copy ({sha256(live)[:16]})")
    else:
        print("dashboard source not given: testing the vendored protocol.mjs copy only")

    node = shutil.which(args.node)
    if node is None:
        print("Node.js not found; install it or pass --node", file=sys.stderr)
        return 1
    env = dict(os.environ)
    env.setdefault("AQUATAP_VECTORS", str(REPO / "build" / "swim_packets-tests" / "vectors.json"))
    result = subprocess.run([node, "--test", str(REPO / "tools" / "dashboard_contract.test.mjs")],
                            cwd=REPO, env=env)
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
