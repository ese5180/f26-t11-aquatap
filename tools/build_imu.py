#!/usr/bin/env python3
"""Build/package the IMU profile in an activated NCS environment; never flash."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys

from check import REPO, run_command


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, required=True)
    parser.add_argument("--build", type=Path, help="default: build/imu or build/power")
    parser.add_argument("--low-power", action="store_true", help="include automatic idle mode")
    parser.add_argument("--version", help="bench image version major.minor.revision; leaves VERSION unchanged")
    key = parser.add_mutually_exclusive_group(required=True)
    key.add_argument("--key", type=Path, help="existing key trusted by the target board")
    key.add_argument("--test-key", action="store_true", help="compile-only key; not for a board update")
    args = parser.parse_args()
    variant = "power" if args.low_power else "imu"
    sdk = args.sdk.resolve()
    build = (args.build or REPO / "build" / variant).resolve()
    app = REPO / "aquatap_ble"
    profile = app / "fota"
    generated = build.parent / ("build-config-" + build.name)
    generated.mkdir(parents=True, exist_ok=True)
    log = REPO / "build" / (variant + "-build.log")
    log.parent.mkdir(parents=True, exist_ok=True)
    environment = os.environ.copy()
    environment["ZEPHYR_BASE"] = (sdk / "zephyr").as_posix()
    try:
        if not (sdk / ".west/config").is_file() or not (sdk / "zephyr/CMakeLists.txt").is_file():
            raise ValueError("--sdk must name the nRF Connect SDK west workspace root")
        signing_key = args.key.resolve() if args.key else generated / "compile-only-signing.pem"
        if args.test_key:
            print("Compile-only signing key: do not use these images on installed boards.")
            if not signing_key.exists():
                subprocess.run([sys.executable, str(sdk / "bootloader/mcuboot/scripts/imgtool.py"),
                                "keygen", "-t", "ecdsa-p256", "-k", str(signing_key)], check=True)
        if not signing_key.is_file():
            raise ValueError(f"Restore the target board's signing key: {signing_key}")
        sys_config = (profile / "sysbuild.conf").read_text().replace(
            "$(AQUATAP_SIGNING_KEY)", signing_key.as_posix())
        (generated / "sysbuild.conf").write_text(sys_config, encoding="utf-8")
        config = (profile / "app.conf").read_text() + "\n" + (app / "imu/checkoff.conf").read_text()
        if args.low_power:
            config += "\n" + (app / "power/low-power.conf").read_text()
        fields = dict(re.findall(r"(?m)^\s*(\w+)\s*=\s*(\d+)\s*$", (app / "VERSION").read_text()))
        version = ".".join(fields[name] for name in ("VERSION_MAJOR", "VERSION_MINOR", "PATCHLEVEL"))
        image_version = version + "+" + fields["VERSION_TWEAK"]
        if args.version:
            if not re.fullmatch(r"\d+\.\d+\.\d+", args.version):
                raise ValueError("--version must be major.minor.revision")
            version, image_version = args.version, args.version + "+0"
            config += ('\nCONFIG_MCUBOOT_IMGTOOL_SIGN_VERSION="' + image_version + '"\n'
                       'CONFIG_BT_DIS_FW_REV_STR="' + image_version + '"\n')
        (generated / "app.conf").write_text(config, encoding="utf-8")
        command = [sys.executable, "-m", "west", "build", "-d", str(build), "-b",
                   "xiao_ble/nrf52840/sense", "--sysbuild", str(app), "--",
                   "-DSB_CONF_FILE=" + (generated / "sysbuild.conf").as_posix(),
                   "-USB_CONFIG_BOOT_SIGNATURE_KEY_FILE",
                   "-DEXTRA_CONF_FILE=" + (generated / "app.conf").as_posix(),
                   "-DDTC_OVERLAY_FILE=" + (profile / "app.overlay").as_posix() + ";" +
                   (app / "imu/checkoff.overlay").as_posix(),
                   "-Dmcuboot_EXTRA_CONF_FILE=" + (profile / "mcuboot.conf").as_posix(),
                   "-Dmcuboot_DTC_OVERLAY_FILE=" + (profile / "mcuboot.overlay").as_posix()]
        run_command(command, cwd=sdk, env=environment, log_path=log, timeout=2400)
        package = [sys.executable, str(profile / "package.py"), "--sdk", str(sdk),
                     "--build", str(build), "--key", str(signing_key), "--version", version,
                     "--image-version", image_version, "--imu"]
        if args.low_power:
            package.append("--low-power")
        run_command(package, env=environment,
                    log_path=REPO / "build" / (variant + "-package.log"))
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
