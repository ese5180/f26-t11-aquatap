#!/usr/bin/env python3
"""Compile and package the MVP firmware (swim + six-axis IMU + Memfault fleet) in
an activated nRF Connect SDK environment. Never flashes anything.

Same configuration as `aquatap_ble/fota/build.ps1 -Swim -Fleet`. The project key
is always the placeholder (`package.py --cloud-key-placeholder`), and without
--expect-key-fingerprint the output is labelled compile-only. CI runs this with
--test-key; installable releases come from build.ps1 ... -ExpectKeyFingerprint
<board key> -Release (docs/mvp/RELEASE.md).
"""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys

from check import REPO, run_command

# Must match PLACEHOLDER_CLOUD_KEY in aquatap_ble/fota/package.py.
PLACEHOLDER_CLOUD_KEY = "AQUATAP_PLACEHOLDER_PROJECT_KEY"


def enclosing_west_workspace(build: Path, sdk: Path):
    """The nearest west workspace above `build` when it is not the SDK, else None.

    West uses the nearest `.west` above the working directory. Memfault's
    build-metadata step runs west from the build directory, so a foreign
    workspace there (e.g. a stray %USERPROFILE%\\.west) breaks the build.
    """
    for parent in build.parents:
        if (parent / ".west").is_dir():
            return None if parent.resolve() == sdk.resolve() else parent
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sdk", type=Path, required=True)
    parser.add_argument("--build", type=Path, help="default: build/mvp")
    parser.add_argument("--version", help="image version major.minor.revision; leaves VERSION unchanged")
    parser.add_argument("--expect-key-fingerprint",
                        help="only with --key: package as installable for the board trusting this key")
    key = parser.add_mutually_exclusive_group(required=True)
    key.add_argument("--key", type=Path, help="existing key trusted by the target board")
    key.add_argument("--test-key", action="store_true", help="compile-only key; never for a board update")
    args = parser.parse_args()

    sdk = args.sdk.resolve()
    build = (args.build or REPO / "build" / "mvp").resolve()
    app = REPO / "aquatap_ble"
    profile = app / "fota"
    generated = build.parent / ("build-config-" + build.name)
    log = REPO / "build" / "mvp-build.log"
    environment = os.environ.copy()
    environment["ZEPHYR_BASE"] = (sdk / "zephyr").as_posix()
    try:
        if not (sdk / ".west/config").is_file() or not (sdk / "zephyr/CMakeLists.txt").is_file():
            raise ValueError("--sdk must name the nRF Connect SDK west workspace root")
        if args.expect_key_fingerprint and not args.key:
            raise ValueError("--expect-key-fingerprint needs --key (a test key is never installable)")
        if args.version and not re.fullmatch(r"\d+\.\d+\.\d+", args.version):
            raise ValueError("--version must be major.minor.revision")
        workspace = enclosing_west_workspace(build, sdk)
        if workspace is not None:
            raise ValueError(f"west workspace {workspace} encloses {build}; Memfault's build-metadata "
                             "step would use it instead of the SDK. Choose --build outside it.")
        generated.mkdir(parents=True, exist_ok=True)
        log.parent.mkdir(parents=True, exist_ok=True)

        signing_key = args.key.resolve() if args.key else generated / "compile-only-signing.pem"
        if args.test_key:
            print("Compile-only signing key: do not install these images on any board.")
            if not signing_key.exists():
                subprocess.run([sys.executable, str(sdk / "bootloader/mcuboot/scripts/imgtool.py"),
                                "keygen", "-t", "ecdsa-p256", "-k", str(signing_key)], check=True)
        if not signing_key.is_file():
            raise ValueError(f"Restore the target board's signing key: {signing_key}")
        sys_config = (profile / "sysbuild.conf").read_text().replace(
            "$(AQUATAP_SIGNING_KEY)", signing_key.as_posix())
        (generated / "sysbuild.conf").write_text(sys_config, encoding="utf-8")

        fields = dict(re.findall(r"(?m)^\s*(\w+)\s*=\s*(\d+)\s*$", (app / "VERSION").read_text()))
        version = ".".join(fields[name] for name in ("VERSION_MAJOR", "VERSION_MINOR", "PATCHLEVEL"))
        image_version = version + "+" + fields["VERSION_TWEAK"]
        if args.version:
            version, image_version = args.version, args.version + "+0"
        config = "\n".join((profile / name).read_text() for name in ("app.conf", "cloud.conf", "fleet.conf"))
        config += "\n" + (app / "swim/swim.conf").read_text()
        config += (f'\nCONFIG_MEMFAULT_NCS_PROJECT_KEY="{PLACEHOLDER_CLOUD_KEY}"\n'
                   f'CONFIG_MEMFAULT_NCS_FW_VERSION="{version}"\n')
        if args.version:
            config += (f'CONFIG_MCUBOOT_IMGTOOL_SIGN_VERSION="{image_version}"\n'
                       f'CONFIG_BT_DIS_FW_REV_STR="{image_version}"\n')
        (generated / "app.conf").write_text(config, encoding="utf-8")

        command = [sys.executable, "-m", "west", "build", "-d", str(build), "-b",
                   "xiao_ble/nrf52840/sense", "--sysbuild", str(app), "--",
                   "-DSB_CONF_FILE=" + (generated / "sysbuild.conf").as_posix(),
                   "-USB_CONFIG_BOOT_SIGNATURE_KEY_FILE",
                   "-DEXTRA_CONF_FILE=" + (generated / "app.conf").as_posix(),
                   "-DDTC_OVERLAY_FILE=" + (profile / "app.overlay").as_posix() + ";" +
                   (app / "swim/swim.overlay").as_posix(),
                   "-Dmcuboot_EXTRA_CONF_FILE=" + (profile / "mcuboot.conf").as_posix(),
                   "-Dmcuboot_DTC_OVERLAY_FILE=" + (profile / "mcuboot.overlay").as_posix()]
        run_command(command, cwd=sdk, env=environment, log_path=log, timeout=2400)

        package = [sys.executable, str(profile / "package.py"), "--sdk", str(sdk),
                   "--build", str(build), "--key", str(signing_key), "--version", version,
                   "--image-version", image_version, "--cloud", "--fleet", "--swim",
                   "--cloud-key-placeholder"]
        if args.expect_key_fingerprint:
            package += ["--expect-key-fingerprint", args.expect_key_fingerprint]
        run_command(package, env=environment, log_path=REPO / "build" / "mvp-package.log")
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
