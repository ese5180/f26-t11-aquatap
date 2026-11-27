#!/usr/bin/env python3
"""Validate an AquaTap FOTA build and package the installation files.

Invoked by build.ps1 after `west build`. Never writes to a device.

Checks (any failure stops packaging):
  * the signed application verifies with the board's ECDSA P-256 key (imgtool);
  * the MCUboot header carries the expected version, and the DIS firmware
    revision string compiled into the application matches it;
  * the signed image, trailer included, fits the 660 KiB slot;
  * MCUboot was built with downgrade prevention, primary-slot validation and
    watchdog feeding; the application with encrypted (or authenticated) SMP
    and alert characteristics, the watchdog, and the update supervision;
  * the BLE OTA transport sizes are the ones the iOS updater needs;
  * fleet variant: Memfault flash coredump storage, reboot tracking and the
    generated flash layout (diagnostics.py), so a crash record cannot be lost
    at the next reboot;
  * every UF2 block of the installation files lands inside its partition.

Outputs in <build>/install/:
  00-aquatap-<ver>-usb-install.uf2 (MCUboot + application), 01-mcuboot.uf2,
  02-aquatap-<ver>-signed.uf2, aquatap-<ver>.signed.bin, (cloud/fleet)
  aquatap-<ver>.elf and aquatap-<ver>-dfu.zip, and manifest.json with the
  SHA-256 of every file plus the configuration evidence listed above.
"""

import argparse
import datetime
import hashlib
import json
import re
import shutil
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from diagnostics import validate_diagnostics  # noqa: E402

# Flash layout (must match fota/partitions.overlay)
MCUBOOT_START, MCUBOOT_END = 0x27000, 0x37000
SLOT0_START, SLOT0_END = 0x37000, 0xDC000
COREDUMP_START, COREDUMP_END = 0xDC000, 0xEC000
UF2_FAMILY_NRF52840 = 0xADA52840
IMAGE_MAGIC = 0x96F3B83D

# Configuration that must hold for the security and robustness claims.
REQUIRED_MCUBOOT = (
    "CONFIG_BOOT_SIGNATURE_TYPE_ECDSA_P256=y",
    "CONFIG_BOOT_SWAP_USING_SCRATCH=y",
    "CONFIG_BOOT_VALIDATE_SLOT0=y",
    "CONFIG_MCUBOOT_DOWNGRADE_PREVENTION=y",
    "CONFIG_BOOT_WATCHDOG_FEED=y",
    "CONFIG_BOOT_MAX_IMG_SECTORS_AUTO=y",
)
REQUIRED_APP = (
    "CONFIG_BOOTLOADER_MCUBOOT=y",
    "CONFIG_MCUBOOT_BOOTLOADER_MODE_SWAP_SCRATCH=y",
    "CONFIG_MCUBOOT_BOOTLOADER_NO_DOWNGRADE=y",
    "CONFIG_AQUATAP_FOTA=y",
    "CONFIG_WATCHDOG=y",
    "CONFIG_HWINFO=y",
    "CONFIG_MCUMGR_GRP_IMG_UPLOAD_CHECK_HOOK=y",
    "CONFIG_MCUMGR_GRP_OS_RESET_HOOK=y",
    "CONFIG_BT_SMP_SC_PAIR_ONLY=y",
    "CONFIG_BT_L2CAP_TX_MTU=247",
    "CONFIG_BT_BUF_ACL_RX_SIZE=251",
    "CONFIG_BT_BUF_ACL_TX_SIZE=251",
    "CONFIG_BT_CTLR_DATA_LENGTH_MAX=251",
)
FORBIDDEN_APP = (
    "CONFIG_MCUMGR_TRANSPORT_BT_PERM_RW=y",  # SMP without a paired link
    "CONFIG_BT_IAS_SEC_NONE=y",              # alert level writable by anyone
    "CONFIG_RESET_ON_FATAL_ERROR=y",         # would replace the breadcrumb handler
)
REQUIRED_FLEET = (
    "CONFIG_AQUATAP_FLEET_DEMO=y",
    "CONFIG_MEMFAULT_METRICS_HEARTBEAT_INTERVAL_SECS=60",
    "CONFIG_MEMFAULT_METRICS_DEFAULT_SET_ENABLE=y",
    "CONFIG_MEMFAULT_REBOOT_REASON_GET_HWINFO=y",
    "CONFIG_MEMFAULT_FAULT_HANDLER_RETURN=y",
)


# Written into CONFIG_MEMFAULT_NCS_PROJECT_KEY by build.ps1 -AllowPlaceholderCloudKey.
# Memfault rejects uploads carrying it: such an image is installable over BLE
# but cannot demonstrate live cloud data.
PLACEHOLDER_CLOUD_KEY = "AQUATAP_PLACEHOLDER_PROJECT_KEY"


def fail(msg):
    raise SystemExit(f"package: {msg}")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_config(path: Path) -> set:
    return {line.strip() for line in path.read_text().splitlines() if line and not line.startswith("#")}


def config_value(config: set, name: str):
    prefix = name + "="
    for line in config:
        if line.startswith(prefix):
            return line[len(prefix):].strip('"')
    return None


def check_config(name: str, config: set, required, forbidden=()):
    for setting in required:
        if setting not in config:
            fail(f"{name}: required setting missing: {setting}")
    for setting in forbidden:
        if setting in config:
            fail(f"{name}: forbidden setting present: {setting}")


def check_imu_config(config: set):
    check_config("IMU profile", config, (
        "CONFIG_AQUATAP_IMU_DEMO=y", "CONFIG_SENSOR=y", "CONFIG_LSM6DSL=y",
        "CONFIG_I2C=y", "CONFIG_LSM6DSL_ACCEL_FS=0",
        "CONFIG_LSM6DSL_ACCEL_ODR=0", "CONFIG_LSM6DSL_GYRO_ODR=0",
    ))
    settings = {}
    for key, low, high in (("PERIOD_MS", 20, 1000), ("THRESHOLD_MG", 1, 8000),
                           ("HOLD_MS", 20, 5000), ("COOLDOWN_MS", 20, 10000)):
        try:
            value = int(config_value(config, "CONFIG_AQUATAP_IMU_" + key))
        except (TypeError, ValueError):
            fail(f"IMU profile: missing or invalid {key}")
        if not low <= value <= high:
            fail(f"IMU profile: {key} outside {low}..{high}")
        settings[key.lower()] = value
    if settings["cooldown_ms"] < settings["hold_ms"]:
        fail("IMU profile: cooldown must cover hold time")
    return settings


def check_swim_config(config: set):
    check_config("swim profile", config, (
        "CONFIG_AQUATAP_SWIM=y", "CONFIG_SERIAL=y", "CONFIG_UART_INTERRUPT_DRIVEN=y",
        "CONFIG_I2C=y",
    ), ("CONFIG_AQUATAP_IMU_DEMO=y",))
    settings = {}
    for key, low, high in (("RANGE_MM", 300, 6000), ("CLOSE_MM", 200, 6000),
                           ("TURN_MM", 100, 6000), ("HYSTERESIS_MM", 0, 1000)):
        try:
            value = int(config_value(config, "CONFIG_AQUATAP_SWIM_" + key))
        except (TypeError, ValueError):
            fail(f"swim profile: missing or invalid {key}")
        if not low <= value <= high:
            fail(f"swim profile: {key} outside {low}..{high}")
        settings[key.lower()] = value
    if not settings["turn_mm"] < settings["close_mm"] < settings["range_mm"]:
        fail("swim profile: distances must be ordered TURN < CLOSE < RANGE")
    if "CONFIG_AQUATAP_SWIM_IMU=y" in config:
        check_config("swim IMU", config, (
            "CONFIG_SENSOR=y", "CONFIG_LSM6DSL=y", "CONFIG_LSM6DSL_ACCEL_FS=0",
            "CONFIG_LSM6DSL_ACCEL_ODR=0", "CONFIG_LSM6DSL_GYRO_FS=0",
            "CONFIG_LSM6DSL_GYRO_ODR=0", "CONFIG_LSM6DSL_TRIGGER_NONE=y",
        ))
        period = int(config_value(config, "CONFIG_AQUATAP_SWIM_IMU_PERIOD_MS") or 0)
        if not 20 <= period <= 50:
            fail("swim IMU: acquisition period outside 20..50 ms")
        settings["imu_period_ms"] = period
        settings["motion_metrics"] = "prototype candidates; pool validation pending"
    return settings


def check_cloud_key(config: set, placeholder: bool) -> str:
    """Manifest text for the Memfault project key; never returns the key itself."""
    project_key = config_value(config, "CONFIG_MEMFAULT_NCS_PROJECT_KEY") or ""
    if placeholder:
        if project_key != PLACEHOLDER_CLOUD_KEY:
            fail("--cloud-key-placeholder given but the image carries a different project key")
        return ("PLACEHOLDER: Memfault will reject uploads from this image; "
                "live cloud data cannot be verified with it")
    if project_key == PLACEHOLDER_CLOUD_KEY:
        fail("image carries the placeholder project key; package it with --cloud-key-placeholder")
    if not re.fullmatch(r"[A-Za-z0-9]{32}", project_key):
        fail("CONFIG_MEMFAULT_NCS_PROJECT_KEY is not a 32-character project key")
    return "configured (value kept out of this manifest)"


def check_release_key(fingerprint: str, expected) -> str:
    """'installable' only for the key the target board's MCUboot trusts."""
    if expected and fingerprint != expected:
        fail(f"signing key fingerprint {fingerprint} does not match the board's trusted key "
             f"{expected}; the board would reject this image")
    return "installable" if expected else "compile-only"


def check_power_config(config: set):
    check_imu_config(config)
    check_config("low-power profile", config,
                 ("CONFIG_AQUATAP_LOW_POWER=y", "CONFIG_PM_DEVICE=y", "CONFIG_SERIAL=y"),
                 ("CONFIG_PM_DEVICE_RUNTIME=y", "CONFIG_UART_CONSOLE=y",
                  "CONFIG_LOG_BACKEND_UART=y"))
    settings = {}
    for key, low, high in (("TIMEOUT_MS", 1000, 600000), ("ADV_INTERVAL_MS", 100, 10240)):
        try:
            value = int(config_value(config, "CONFIG_AQUATAP_IDLE_" + key))
        except (TypeError, ValueError):
            fail(f"low-power profile: missing or invalid {key}")
        if not low <= value <= high:
            fail(f"low-power profile: {key} outside {low}..{high}")
        settings[key.lower()] = value
    return settings


def parse_version(text: str):
    main, _, build = text.partition("+")
    major, minor, revision = (int(x) for x in main.split("."))
    return major, minor, revision, int(build or 0)


def check_uf2(path: Path, low: int, high: int) -> str:
    raw = path.read_bytes()
    if not raw or len(raw) % 512:
        fail(f"{path.name}: invalid UF2 file length")
    addresses = []
    previous_end = low
    for offset in range(0, len(raw), 512):
        magic0, magic1, flags, addr, size, block, count, family = struct.unpack_from("<8I", raw, offset)
        if (magic0, magic1) != (0x0A324655, 0x9E5D5157):
            fail(f"{path.name}: invalid UF2 magic")
        if struct.unpack_from("<I", raw, offset + 508)[0] != 0x0AB16F30:
            fail(f"{path.name}: invalid UF2 end marker")
        if not flags & 0x2000 or family != UF2_FAMILY_NRF52840 or flags & 1:
            fail(f"{path.name}: unexpected UF2 flags or family")
        if not (0 < size <= 476 and low <= addr and addr + size <= high):
            fail(f"{path.name}: out-of-partition write: {addr:#x}, length {size}")
        if block != offset // 512 or count != len(raw) // 512:
            fail(f"{path.name}: invalid block numbering")
        if addr < previous_end:
            fail(f"{path.name}: overlapping or unordered UF2 blocks")
        previous_end = addr + size
        addresses.append(addr)
    if min(addresses) != low:
        fail(f"{path.name}: wrong start address {min(addresses):#x}")
    digest = sha256_file(path)
    print(f"{path.name}: {len(raw) // 512} blocks inside {low:#x}..{high:#x}, SHA-256 {digest}")
    return digest


def combine_uf2(parts, out: Path):
    """Concatenate UF2 files (ascending addresses) and renumber the blocks."""
    combined = bytearray(b"".join(p.read_bytes() for p in parts))
    total = len(combined) // 512
    for index, offset in enumerate(range(0, len(combined), 512)):
        struct.pack_into("<II", combined, offset + 20, index, total)
    out.write_bytes(combined)


def key_fingerprint(key: Path) -> str:
    """SHA-256 (first 16 hex digits) of the DER public key, to tell keys apart in records."""
    try:
        from cryptography.hazmat.primitives import serialization
    except ImportError:
        return "unavailable"
    private = serialization.load_pem_private_key(key.read_bytes(), password=None)
    der = private.public_key().public_bytes(serialization.Encoding.DER,
                                            serialization.PublicFormat.SubjectPublicKeyInfo)
    return hashlib.sha256(der).hexdigest()[:16]


def ncs_version(sdk: Path) -> str:
    """'3.4.0 (lts)' from the SDK's nrf/VERSION (Zephyr VERSION-file format)."""
    path = sdk / "nrf" / "VERSION"
    if not path.is_file():
        return "unknown"
    fields = dict(re.findall(r"(?m)^\s*(\w+)\s*=\s*(\S*)\s*$", path.read_text()))
    version = ".".join(fields.get(k, "?") for k in ("VERSION_MAJOR", "VERSION_MINOR", "PATCHLEVEL"))
    return version + (f" ({fields['VERSION_METADATA']})" if fields.get("VERSION_METADATA") else "")


def stage_release(dest: Path, release: Path, outputs: dict, manifest: dict):
    """Copy an installable release: OTA files at the top, bootloader files apart."""
    if release.exists() and any(release.iterdir()):
        fail(f"release directory {release} is not empty; releases are never overwritten")
    recovery = release / "usb-recovery-only"
    recovery.mkdir(parents=True, exist_ok=True)
    for name in manifest["ota_files"]:
        shutil.copy2(dest / name, release / name)
    for name in manifest["usb_recovery_files"]:
        shutil.copy2(dest / name, recovery / name)
    shutil.copy2(dest / "manifest.json", release / "manifest.json")
    lines = [f"{outputs[n]}  {n}" for n in manifest["ota_files"]]
    lines += [f"{outputs[n]}  usb-recovery-only/{n}" for n in manifest["usb_recovery_files"]]
    (release / "SHA256SUMS").write_text("\n".join(lines) + "\n", newline="\n")
    (recovery / "README.txt").write_text(
        "These files rewrite MCUboot (00- also contains the application). Use them only to\n"
        "recover a board over USB. They embed the same trusted key as the OTA image, so they do\n"
        f"not change which images the board accepts (key {manifest['signing_key_fingerprint']}).\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sdk", required=True, type=Path, help="nRF Connect SDK root (contains zephyr/ and bootloader/)")
    ap.add_argument("--build", required=True, type=Path, help="sysbuild build directory")
    ap.add_argument("--key", required=True, type=Path, help="private signing key (PEM)")
    ap.add_argument("--version", required=True, help="expected application version major.minor.revision")
    ap.add_argument("--image-version", required=True, help="expected header/DIS version major.minor.revision+build")
    ap.add_argument("--cloud", action="store_true", help="Memfault / nRF Cloud variant")
    ap.add_argument("--fleet", action="store_true", help="fleet variant (implies --cloud)")
    ap.add_argument("--authenticated", action="store_true", help="built with fota/security-passkey.conf")
    ap.add_argument("--imu", action="store_true", help="onboard IMU checkoff profile")
    ap.add_argument("--low-power", action="store_true", help="automatic idle mode; implies --imu")
    ap.add_argument("--swim", action="store_true", help="swim profile: sonar wall alerts and haptics")
    ap.add_argument("--cloud-key-placeholder", action="store_true",
                    help="built with the placeholder Memfault project key (no live cloud data)")
    ap.add_argument("--expect-key-fingerprint",
                    help="fingerprint of the key the target board's MCUboot trusts; a match makes the "
                         "output an installable release, anything else is compile-only")
    ap.add_argument("--release-dir", type=Path,
                    help="stage an installable release here (OTA files, manifest, USB recovery files)")
    args = ap.parse_args()
    if args.low_power:
        args.imu = True
    if args.fleet:
        args.cloud = True

    build = args.build
    app_root = Path(__file__).resolve().parents[1]
    # sysbuild names the application image after its directory, so a copy of
    # the tree under a short path keeps working.
    app_dir = build / app_root.name / "zephyr"
    mcuboot_dir = build / "mcuboot" / "zephyr"
    signed = app_dir / "zephyr.signed.bin"
    boot_uf2 = mcuboot_dir / "zephyr.uf2"
    for required in (signed, boot_uf2, app_dir / ".config", mcuboot_dir / ".config"):
        if not required.is_file():
            fail(f"missing build output {required}")

    dest = build / "install"
    dest.mkdir(exist_ok=True)
    ver = args.version
    evidence = {}

    # --- configuration ----------------------------------------------------
    app_cfg = read_config(app_dir / ".config")
    boot_cfg = read_config(mcuboot_dir / ".config")
    check_config("mcuboot", boot_cfg, REQUIRED_MCUBOOT)
    check_config("application", app_cfg, REQUIRED_APP, FORBIDDEN_APP)
    smp_perm = "CONFIG_MCUMGR_TRANSPORT_BT_PERM_RW_AUTHEN=y" if args.authenticated \
        else "CONFIG_MCUMGR_TRANSPORT_BT_PERM_RW_ENCRYPT=y"
    ias_perm = "CONFIG_BT_IAS_SEC_AUTH=y" if args.authenticated else "CONFIG_BT_IAS_SEC_ENC=y"
    check_config("application", app_cfg, (smp_perm, ias_perm))
    imu_settings = check_imu_config(app_cfg) if args.imu else None
    power_settings = check_power_config(app_cfg) if args.low_power else None
    if not args.low_power and "CONFIG_AQUATAP_LOW_POWER=y" in app_cfg:
        fail("low-power firmware must be packaged with --low-power")
    swim_settings = check_swim_config(app_cfg) if args.swim else None
    if not args.swim and "CONFIG_AQUATAP_SWIM=y" in app_cfg:
        fail("swim firmware must be packaged with --swim")
    if args.cloud:
        check_config("application", app_cfg, ("CONFIG_BT_MDS=y", "CONFIG_MEMFAULT=y",
                                              f'CONFIG_MEMFAULT_NCS_FW_VERSION="{ver}"'))
        cloud_key_state = check_cloud_key(app_cfg, args.cloud_key_placeholder)
    else:
        cloud_key_state = "not applicable (no cloud variant)"
    fingerprint = key_fingerprint(args.key)
    release_class = check_release_key(fingerprint, args.expect_key_fingerprint)
    if args.fleet:
        check_config("application", app_cfg, REQUIRED_FLEET)
        # Generated bootloader and application, not just source overlays:
        # coredump flash untouched by swaps, reboot info above MCUboot's RAM.
        try:
            validate_diagnostics((app_dir / ".config").read_text(), (mcuboot_dir / ".config").read_text(),
                                 (app_dir / "zephyr.map").read_text(), (mcuboot_dir / "zephyr.map").read_text(),
                                 storage="flash", app_dts=(app_dir / "zephyr.dts").read_text(),
                                 boot_dts=(mcuboot_dir / "zephyr.dts").read_text())
        except ValueError as exc:
            fail(f"fleet diagnostics: {exc}")
        print("Fleet configuration, coredump flash storage and reboot-info placement verified.")
    evidence["mcuboot"] = sorted(REQUIRED_MCUBOOT)
    evidence["application"] = sorted(REQUIRED_APP + (smp_perm, ias_perm) + (REQUIRED_FLEET if args.fleet else ()))
    evidence["application_absent"] = sorted(FORBIDDEN_APP)
    for name in ("CONFIG_AQUATAP_WDT_TIMEOUT_MS", "CONFIG_AQUATAP_ACCEPT_MIN_UPTIME_S",
                 "CONFIG_AQUATAP_ACCEPT_DEADLINE_S", "CONFIG_AQUATAP_RESTART_LIMIT",
                 "CONFIG_AQUATAP_HEALTHY_UPTIME_S", "CONFIG_BT_DEVICE_NAME",
                 "CONFIG_MCUBOOT_UPDATE_FOOTER_SIZE"):
        evidence[name] = config_value(app_cfg, name)

    # --- signature and version --------------------------------------------
    imgtool = args.sdk / "bootloader" / "mcuboot" / "scripts" / "imgtool.py"
    subprocess.run([sys.executable, str(imgtool), "verify", "-k", str(args.key), str(signed)], check=True)

    payload = signed.read_bytes()
    magic, _load, hdr_size, _prot, img_size, _flags, major, minor, revision, build_num = \
        struct.unpack_from("<IIHHIIBBHI", payload, 0)
    if magic != IMAGE_MAGIC:
        fail("signed image header magic mismatch")
    expected = parse_version(args.image_version)
    if (major, minor, revision, build_num) != expected:
        fail(f"signed header version {major}.{minor}.{revision}+{build_num}, expected {args.image_version}")
    if config_value(app_cfg, "CONFIG_MCUBOOT_IMGTOOL_SIGN_VERSION") != args.image_version:
        fail("CONFIG_MCUBOOT_IMGTOOL_SIGN_VERSION does not match the requested image version")
    if config_value(app_cfg, "CONFIG_BT_DIS_FW_REV_STR") != args.image_version:
        fail("CONFIG_BT_DIS_FW_REV_STR does not match the image version (phones would show the wrong revision)")
    if args.image_version.encode() not in payload:
        fail("DIS firmware revision string not found in the application image")
    if config_value(app_cfg, "CONFIG_BT_DEVICE_NAME").encode() not in payload:
        fail("advertised device name not found in the application image")

    # --- size against the slot --------------------------------------------
    footer = int(config_value(app_cfg, "CONFIG_MCUBOOT_UPDATE_FOOTER_SIZE") or "0", 0)
    slot_size = SLOT0_END - SLOT0_START
    if len(payload) + footer > slot_size:
        fail(f"signed image ({len(payload)} B) plus swap trailer ({footer} B) exceeds the {slot_size} B slot")
    print(f"signed image {len(payload)} B + trailer {footer} B = {100 * (len(payload) + footer) / slot_size:.1f}% of slot")

    # --- installation files -----------------------------------------------
    outputs = {}
    boot_out = dest / "01-mcuboot.uf2"
    shutil.copy2(boot_uf2, boot_out)
    outputs[boot_out.name] = check_uf2(boot_out, MCUBOOT_START, MCUBOOT_END)

    app_out = dest / f"02-aquatap-{ver}-signed.uf2"
    subprocess.run([sys.executable, str(args.sdk / "zephyr" / "scripts" / "build" / "uf2conv.py"),
                    str(signed), "--convert", "--base", hex(SLOT0_START), "--family",
                    hex(UF2_FAMILY_NRF52840), "--output", str(app_out)], check=True)
    outputs[app_out.name] = check_uf2(app_out, SLOT0_START, SLOT0_END)

    # MCUboot and application in one file: a first installation, and the only
    # safe way onto this slot layout for a board installed with the former
    # 724 KiB slots (the swap trailer moves with the slot end).
    combo_out = dest / f"00-aquatap-{ver}-usb-install.uf2"
    combine_uf2((boot_out, app_out), combo_out)
    outputs[combo_out.name] = check_uf2(combo_out, MCUBOOT_START, SLOT0_END)

    ble_out = dest / f"aquatap-{ver}.signed.bin"
    shutil.copy2(signed, ble_out)
    outputs[ble_out.name] = sha256_file(ble_out)

    if args.cloud:
        elf_out = dest / f"aquatap-{ver}.elf"
        shutil.copy2(app_dir / "zephyr.elf", elf_out)
        outputs[elf_out.name] = sha256_file(elf_out)
        release = build / "dfu_application.zip"
        with zipfile.ZipFile(release) as archive:
            images = [name for name in archive.namelist() if name.endswith(".bin")]
            if len(images) != 1 or archive.read(images[0]) != payload:
                fail("cloud ZIP does not contain the verified signed application")
        zip_out = dest / f"aquatap-{ver}-dfu.zip"
        shutil.copy2(release, zip_out)
        outputs[zip_out.name] = sha256_file(zip_out)

    manifest = {
        "product": "AquaTap wearable (xiao_ble/nrf52840/sense)",
        "imu_checkoff_profile": args.imu,
        "imu_settings": imu_settings,
        "low_power_profile": args.low_power,
        "idle_settings": power_settings,
        "swim_profile": args.swim,
        "swim_imu_profile": "CONFIG_AQUATAP_SWIM_IMU=y" in app_cfg,
        "swim_settings": swim_settings,
        "version": ver,
        "image_version": args.image_version,
        "variant": "fleet" if args.fleet else "cloud" if args.cloud else "ble",
        "pairing": "authenticated (fixed passkey)" if args.authenticated else "encrypted (LESC Just Works)",
        "built": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "release_class": release_class,
        "trusted_key_check": (f"matches expected board key {args.expect_key_fingerprint}"
                              if args.expect_key_fingerprint else
                              "not checked: do not install on a board without verifying its key"),
        "cloud_project_key": cloud_key_state,
        "ncs_version": ncs_version(args.sdk),
        "signing_key": str(args.key),
        "signing_key_fingerprint": fingerprint,
        "mcuboot_size": (mcuboot_dir / "zephyr.bin").stat().st_size,
        "application_size": img_size + hdr_size,
        "signed_image_size": len(payload),
        "flash_layout": {
            "mcuboot": f"{MCUBOOT_START:#x}-{MCUBOOT_END:#x}",
            "slot0": f"{SLOT0_START:#x}-{SLOT0_END:#x}",
            "coredump": f"{COREDUMP_START:#x}-{COREDUMP_END:#x}",
            "slot1_qspi": "0x0-0xa5000",
            "scratch_qspi": "0xb5000-0xb6000",
        },
        "initial_install": f"USB: {combo_out.name} (MCUboot + application). Boards on the former 724 KiB "
                           "slot layout must take this file; an application-only update across the layout "
                           "change is never confirmed by the old bootloader.",
        "files": outputs,
        "ota_files": sorted(n for n in outputs if not n.startswith(("00-", "01-"))),
        "usb_recovery_files": sorted(n for n in outputs if n.startswith(("00-", "01-"))),
        "installation_prerequisites": [
            "Board runs MCUboot on the 165-sector layout and trusts key "
            f"{fingerprint} (USB drive CURRENT.UF2 check, or a prior release record).",
            f"Installed application version below {ver} (MCUboot downgrade prevention).",
            "BLE: nRF Connect Device Manager over an encrypted (paired) link; disconnect the "
            "browser dashboard first, the wearable accepts one connection.",
            "USB: copy the application-only 02-*.uf2 to the XIAO drive (double-tap reset). "
            "00-/01- files rewrite the bootloader and are for recovery only.",
        ],
        "configuration_evidence": evidence,
        "build_configuration": {name: config_value(app_cfg, name) for name in (
            "CONFIG_AQUATAP_SWIM", "CONFIG_AQUATAP_SWIM_IMU", "CONFIG_AQUATAP_FLEET_DEMO",
            "CONFIG_MEMFAULT", "CONFIG_BT_MDS", "CONFIG_MEMFAULT_METRICS_HEARTBEAT_INTERVAL_SECS",
            "CONFIG_MEMFAULT_NCS_FW_VERSION", "CONFIG_MEMFAULT_NCS_FW_TYPE",
            "CONFIG_MEMFAULT_NCS_HW_VERSION", "CONFIG_BT_MAX_CONN", "CONFIG_BT_DEVICE_NAME",
            "CONFIG_AQUATAP_SWIM_IMU_PERIOD_MS", "CONFIG_AQUATAP_SONAR_PERIOD_MS",
            "CONFIG_AQUATAP_WDT_TIMEOUT_MS")},
    }
    (dest / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (dest / "SHA256SUMS").write_text("".join(f"{h}  {n}\n" for n, h in sorted(outputs.items())),
                                     newline="\n")

    if args.release_dir:
        if release_class != "installable":
            fail("refusing to stage a release without --expect-key-fingerprint: "
                 "compile-only output stays in the build directory")
        stage_release(dest, args.release_dir.resolve(), outputs, manifest)
        print(f"Installable release staged in {args.release_dir}")

    print(f"Packaging passed: {dest}")
    print("Hardware boot, update, revert and rejection tests remain to be run (fota/README.md).")


if __name__ == "__main__":
    main()
