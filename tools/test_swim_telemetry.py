#!/usr/bin/env python3
"""Compile and execute the Memfault product-metric mapping (swim_telemetry.c) natively."""
from test_motion import main

if __name__ == "__main__":
    raise SystemExit(main("swim_telemetry", ["swim_telemetry.c"]))
