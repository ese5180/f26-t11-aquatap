#!/usr/bin/env python3
"""Compile and execute the swim service wire-format tests natively.

Also writes build/swim_packets-tests/vectors.json, which
tools/dashboard_contract.test.mjs decodes with the dashboard's protocol.mjs.
"""
from test_motion import REPO, main

if __name__ == "__main__":
    vectors = REPO / "build" / "swim_packets-tests" / "vectors.json"
    raise SystemExit(main("swim_packets", ["swim_packets.c", "swim_policy.c"],
                          ("--vectors", vectors.as_posix())))
