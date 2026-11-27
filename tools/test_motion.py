#!/usr/bin/env python3
"""Compile and execute a wearable policy with native GCC/Clang (default: motion)."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

REPO = Path(__file__).resolve().parents[1]


def main(suite="motion", sources=None, args_for_test=()):
    """sources: files in aquatap_ble/src to link (default <suite>_policy.c)."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", default=os.environ.get("CC", "gcc"),
                        help="GCC/Clang executable, or its full path")
    args = parser.parse_args()
    compiler = shutil.which(args.cc)
    if compiler is None:
        parser.error("Native C compiler not found; specify --cc /path/to/gcc")
    output = REPO / "build" / (suite + "-tests")
    output.mkdir(parents=True, exist_ok=True)
    executable = output / (suite + "-tests" + (".exe" if os.name == "nt" else ""))
    source = REPO / "aquatap_ble" / "src"
    environment = os.environ.copy()
    environment["PATH"] = str(Path(compiler).parent) + os.pathsep + environment.get("PATH", "")
    commands = [
        [compiler, "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2",
         "-I", str(source), *[str(source / name) for name in (sources or [suite + "_policy.c"])],
         str(REPO / "aquatap_ble/tests" / suite / "main.c"), "-o", str(executable)],
        [str(executable), *[str(a) for a in args_for_test]],
    ]
    try:
        with (output / "result.log").open("w", encoding="utf-8") as log:
            for command in commands:
                result = subprocess.run(command, cwd=REPO, text=True,
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        timeout=120, env=environment)
                print(result.stdout, end="")
                log.write(result.stdout)
                log.flush()
                if result.returncode:
                    print(f"{suite} check failed: exit {result.returncode}", file=sys.stderr)
                    return 1
    except (OSError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
