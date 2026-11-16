#!/usr/bin/env python3
"""Bench commands for an agent running inside the real Hapimatic core.

This program records its own actions. Its journal is not a Hapimatic session
transcript, and importing an old capture never claims a new hardware run.
"""
import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys

REPO = Path(__file__).resolve().parents[1]
EVIDENCE = REPO / 'docs/evidence/hapimatic'
KEY = REPO / 'aquatap_ble/keys/aquatap-signing.pem'


def stamp():
    return dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def run_directory(name, root=EVIDENCE):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}', name):
        raise ValueError('Run name needs 1-80 letters, digits, underscores or hyphens')
    root = Path(root).resolve()
    if root == EVIDENCE.resolve() and not root.is_relative_to(REPO.resolve()):
        raise ValueError('Evidence root escapes the repository')
    directory = (root / name).resolve()
    if not directory.is_relative_to(root):
        raise ValueError('Run directory escapes the evidence folder')
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def copy_new(source, destination):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if destination.exists():
        if sha256(source) == sha256(destination):
            return
        raise ValueError(f'Refusing to overwrite different evidence: {destination}')
    shutil.copy2(source, destination)
    if sha256(source) != sha256(destination):
        raise ValueError('Copied evidence hash mismatch')


def record_process(command, folder, label, *, timeout=2400, cwd=REPO):
    log = folder / f'{label}-{stamp()}.log'
    with log.open('w', encoding='utf-8') as output:
        process = subprocess.run([str(part) for part in command], cwd=cwd,
                                 stdout=output, stderr=subprocess.STDOUT,
                                 timeout=timeout, shell=False)
    if process.returncode:
        raise RuntimeError(f'Command failed with exit {process.returncode}; see {log}')
    return str(log)


def saleae_api():
    try:
        from saleae import automation
    except ImportError as error:
        raise RuntimeError('Install hapimatic/requirements.txt into this Python environment first') from error
    return automation


def status(args, folder=None):
    try:
        dependency = importlib.util.find_spec('saleae.automation') is not None
    except ModuleNotFoundError:
        dependency = False
    result = {'platform': platform.system(), 'python': sys.executable,
              'repository': str(REPO), 'signing_key_present': args.key.is_file(),
              'sdk_workspace_present': (args.sdk / '.west/config').is_file(),
              'hapimatic_on_path': shutil.which('hapi') is not None,
              'systemd_runtime_present': Path('/run/systemd/system').is_dir(),
              'public_core_supported_host': platform.system() == 'Linux' and Path('/run/systemd/system').is_dir(),
              'saleae_api_installed': dependency,
              'hapimatic_session_verified': False,
              'note': 'Keep the real Hapimatic session transcript separately; this CLI cannot prove it was launched through Hapimatic.'}
    if args.probe_saleae:
        api = saleae_api()
        with api.Manager.connect(port=10430, connect_timeout_seconds=4) as manager:
            result['saleae_real_devices'] = [str(device.device_id) for device in
                                            manager.get_devices(include_simulation_devices=False)]
    return result


def build_command(args, directory, *, windows=None):
    if not re.fullmatch(r'\d+\.\d+\.\d+', args.version):
        raise ValueError('Version must be major.minor.revision')
    if not args.key.is_file():
        raise ValueError('Restore the key trusted by this board; this runner never creates keys')
    windows = os.name == 'nt' if windows is None else windows
    if windows:
        if args.key.name != 'aquatap-signing.pem':
            raise ValueError('The Windows FOTA helper expects a file named aquatap-signing.pem')
        return ['powershell.exe', '-NoProfile', '-File', REPO / 'aquatap_ble/fota/build.ps1',
                '-LowPower' if args.profile == 'low-power' else '-Imu',
                '-Version', args.version, '-KeyDirectory', args.key.parent,
                '-Sdk', args.sdk, '-Toolchain', args.toolchain, '-BuildDirectory', directory]
    result = [sys.executable, REPO / 'tools/build_imu.py', '--sdk', args.sdk,
              '--key', args.key, '--build', directory, '--version', args.version]
    if args.profile == 'low-power':
        result.append('--low-power')
    return result


def archive_install(source, destination, profile, key):
    sys.path.insert(0, str(REPO / 'aquatap_ble/fota'))
    from package import key_fingerprint
    source, destination = Path(source), Path(destination)
    manifest = json.loads((source / 'manifest.json').read_text())
    if not manifest.get('imu_checkoff_profile') or manifest.get('low_power_profile') != (profile == 'low-power'):
        raise ValueError('Manifest does not match the requested firmware profile')
    fingerprint = key_fingerprint(key)
    if fingerprint == 'unavailable':
        raise RuntimeError('Install cryptography from hapimatic/requirements.txt to verify the board key')
    if manifest.get('signing_key_fingerprint') != fingerprint:
        raise ValueError('Manifest signing key differs from the selected board key')
    for name, expected in manifest['files'].items():
        if Path(name).name != name or '/' in name or '\\' in name or name.endswith('.pem'):
            raise ValueError('Invalid artifact name in manifest')
        if Path(name).suffix not in ('.uf2', '.bin', '.elf', '.zip'):
            raise ValueError('Unexpected artifact type in manifest')
        if sha256(source / name) != expected:
            raise ValueError(f'Build artifact hash mismatch: {name}')
    destination.mkdir(parents=True, exist_ok=True)
    for name in manifest['files']:
        copy_new(source / name, destination / name)
    copy_new(source / 'manifest.json', destination / 'manifest.json')
    return manifest


def build(args, folder):
    destination = folder / ('firmware-' + args.profile)
    if destination.exists():
        raise ValueError('A successful build is already archived here; choose a new --run for a new iteration')
    directory = args.build_dir
    if directory is None:
        base = Path(os.environ.get('LOCALAPPDATA', Path.home() / 'AppData/Local')) / 'Temp' if os.name == 'nt' else REPO / 'build'
        directory = base / 'aquatap-bench' / (args.profile + '-' + args.version)
    log = record_process(build_command(args, directory), folder, 'build')
    manifest = archive_install(directory / 'install', destination, args.profile, args.key)
    return {'profile': args.profile, 'image_version': manifest['image_version'],
            'artifacts': str(destination), 'build_log': log,
            'manifest_sha256': sha256(destination / 'manifest.json'),
            'flash_performed': False}


def read_board(mount, expected_id):
    mount = Path(mount).resolve()
    info = mount / 'INFO_UF2.TXT'
    if not info.is_file() or info.stat().st_size > 16384:
        raise ValueError('Target is not a readable UF2 bootloader drive')
    text = info.read_text(encoding='utf-8', errors='replace')
    fields = dict(line.split(':', 1) for line in text.splitlines() if ':' in line)
    fields = {key.strip(): value.strip() for key, value in fields.items()}
    if fields.get('Board-ID') != expected_id:
        raise ValueError('UF2 Board-ID differs from --board-id; no file copied')
    compact = re.sub(r'[^a-z0-9]', '', text.lower())
    if 'xiao' not in compact or 'nrf52840' not in compact:
        raise ValueError('Target does not identify as a XIAO nRF52840; no file copied')
    return mount, fields


def flash(args, folder):
    sys.path.insert(0, str(REPO / 'aquatap_ble/fota'))
    from package import SLOT0_START, SLOT0_END, check_uf2, key_fingerprint
    artifacts = folder / ('firmware-' + args.profile)
    manifest = json.loads((artifacts / 'manifest.json').read_text())
    if not re.fullmatch(r'\d+\.\d+\.\d+', manifest['version']):
        raise ValueError('Invalid archived firmware version')
    if not manifest.get('imu_checkoff_profile') or manifest.get('low_power_profile') != (args.profile == 'low-power'):
        raise ValueError('Archived firmware profile does not match the requested profile')
    fingerprint = key_fingerprint(args.key)
    if fingerprint == 'unavailable':
        raise RuntimeError('Install cryptography from hapimatic/requirements.txt to verify the board key')
    if manifest.get('signing_key_fingerprint') != fingerprint:
        raise ValueError('Archived image was built with a different key')
    name = f"02-aquatap-{manifest['version']}-signed.uf2"
    source = artifacts / name
    if sha256(source) != manifest['files'][name]:
        raise ValueError('Archived UF2 does not match its package manifest')
    check_uf2(source, SLOT0_START, SLOT0_END)
    mount, board = read_board(args.mount, args.board_id)
    shutil.copyfile(source, mount / name)
    return {'application_uf2': name, 'sha256': sha256(source), 'board': board,
            'transport': 'USB UF2 application-only copy', 'copy_completed': True,
            'boot_and_image_confirmation_verified': False,
            'next': 'Wait for reboot; record the phone image state as Active and Confirmed.'}


def capture(args, folder, *, api=None):
    if args.label not in ('stationary', 'motion'):
        raise ValueError('Capture label must be stationary or motion')
    if not 1 <= args.seconds <= 120 or args.sample_rate < 2000000:
        raise ValueError('Use 1-120 seconds and a supported rate of at least 2 MS/s')
    sal, csv_path = folder / (args.label + '.sal'), folder / (args.label + '.csv')
    if sal.exists() or csv_path.exists():
        raise ValueError('Capture already exists; choose a new --run to preserve it')
    api = saleae_api() if api is None else api
    with api.Manager.connect(port=10430, connect_timeout_seconds=4) as manager:
        devices = manager.get_devices(include_simulation_devices=False)
        choices = [str(device.device_id) for device in devices]
        selected = args.device
        if selected is None and len(choices) == 1:
            selected = choices[0]
        if selected not in choices:
            raise ValueError(f'Select one connected real device with --device. Available: {choices}')
        channels = [0, 1, 2, 3, 4] if args.idle_marker else [0, 1, 2, 3]
        device_config = api.LogicDeviceConfiguration(enabled_digital_channels=channels,
                                                     digital_sample_rate=args.sample_rate)
        capture_config = api.CaptureConfiguration(capture_mode=api.TimedCaptureMode(duration_seconds=args.seconds))
        print(f'Capturing {args.label} from real device {selected} for {args.seconds}s', file=sys.stderr, flush=True)
        with manager.start_capture(device_id=selected, device_configuration=device_config,
                                   capture_configuration=capture_config) as recording:
            recording.wait()
            recording.save_capture(filepath=str(sal.resolve()))
            export = folder / (args.label + '-export')
            export.mkdir(exist_ok=True)
            recording.export_raw_data_csv(directory=str(export.resolve()), digital_channels=channels,
                                           iso8601_timestamp=False)
            copy_new(export / 'digital.csv', csv_path)
    return {'acquisition': 'live Saleae capture', 'device_id': selected,
            'digital_channels': channels, 'sample_rate': args.sample_rate,
            'requested_seconds': args.seconds,
            'files': {sal.name: sha256(sal), csv_path.name: sha256(csv_path)}}


def import_imu(args, folder):
    results = []
    for source, name in ((args.stationary, 'stationary.csv'), (args.motion, 'motion.csv')):
        copy_new(source, folder / name)
        results.append({'source': str(source.resolve()), 'saved': name, 'sha256': sha256(folder / name)})
    return {'acquisition': 'imported existing CSV exports; not a new live capture', 'files': results}


def analyze(args, folder):
    from verify_imu_capture import load_capture, analyze_capture
    spec = importlib.util.spec_from_file_location('aquatap_uart_evidence', REPO / 'docs/evidence/imu/analyze_uart.py')
    uart = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(uart)
    reports = {}
    for label, expected in (('stationary', 'none'), ('motion', 'some')):
        source = folder / (label + '.csv')
        gpio = analyze_capture(load_capture(source), expect_events=expected)
        gpio.update(capture=source.name, sha256=sha256(source))
        write_json(folder / (label + '-gpio.json'), gpio)
        serial, _, _ = uart.analyze(label, root=folder)
        reports[label] = {'gpio_passed': gpio['passed'], 'uart_passed': serial['passed'],
                          'gpio_report': label + '-gpio.json', 'uart_report': label + '-uart.json'}
    result = {'checks_passed': all(value['gpio_passed'] and value['uart_passed'] for value in reports.values()),
              'reports': reports, 'hapimatic_session_verified': False,
              'remaining': ['Hapimatic session transcript', 'board ID and Active/Confirmed image state',
                            'PPK2 baseline/optimized measurements for checkoff 2']}
    write_json(folder / 'imu-summary.json', result)
    return result


def power(args, folder):
    from compare_power import summarize_capture, compare_captures
    baseline, optimized = folder / 'ppk-baseline.csv', folder / 'ppk-optimized.csv'
    copy_new(args.baseline, baseline)
    copy_new(args.optimized, optimized)
    options = {'voltage': args.voltage, 'time_column': args.time_column,
               'current_column': args.current_column, 'time_unit': args.time_unit,
               'current_unit': args.current_unit, 'start_s': args.start_s, 'duration_s': args.duration_s}
    report = compare_captures(summarize_capture(baseline, **options), summarize_capture(optimized, **options),
                              min_reduction_percent=args.min_reduction_percent)
    report.update(supply_voltage_V=args.voltage, csv_settings=options,
                  acquisition='Imported PPK2 exports; this command does not operate a PPK2',
                  hashes={baseline.name: sha256(baseline), optimized.name: sha256(optimized)})
    write_json(folder / 'power-comparison.json', report)
    return {'checks_passed': report['passed'], 'report': 'power-comparison.json',
            'reduction_percent': report['reduction_percent']}


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument('--run', help='new evidence folder name; reuse it for steps in the same iteration')
    result.add_argument('--key', type=Path, default=KEY)
    result.add_argument('--sdk', type=Path, default=Path(os.environ.get('ZEPHYR_BASE', 'C:/ncs/v3.4.0/zephyr')).parent)
    result.add_argument('--toolchain', type=Path, default=Path('C:/ncs/toolchains/dcbdc366a1'))
    commands = result.add_subparsers(dest='command', required=True)
    check = commands.add_parser('status', help='read-only host/dependency preflight')
    check.add_argument('--probe-saleae', action='store_true')
    firmware = commands.add_parser('build', help='build/sign/archive with the existing board key')
    firmware.add_argument('--profile', choices=('baseline', 'low-power'), required=True)
    firmware.add_argument('--version', required=True)
    firmware.add_argument('--build-dir', type=Path)
    usb = commands.add_parser('flash', help='copy the archived application UF2 to an identified XIAO UF2 drive')
    usb.add_argument('--profile', choices=('baseline', 'low-power'), required=True)
    usb.add_argument('--mount', type=Path, required=True)
    usb.add_argument('--board-id', required=True, help='exact Board-ID from INFO_UF2.TXT')
    record = commands.add_parser('capture', help='capture a real Saleae device using the official API')
    record.add_argument('--label', choices=('stationary', 'motion'), required=True)
    record.add_argument('--device')
    record.add_argument('--seconds', type=float, default=10)
    record.add_argument('--sample-rate', type=int, default=4000000)
    record.add_argument('--idle-marker', action='store_true', help='also capture CH4 wired to XIAO D3')
    imports = commands.add_parser('import-imu', help='copy existing raw digital CSVs; explicitly not a live capture')
    imports.add_argument('--stationary', type=Path, required=True)
    imports.add_argument('--motion', type=Path, required=True)
    commands.add_parser('analyze', help='validate the run CSVs and decode their actual UART data')
    compare = commands.add_parser('power', help='analyze real PPK2 exports; does not control the instrument')
    compare.add_argument('--baseline', type=Path, required=True)
    compare.add_argument('--optimized', type=Path, required=True)
    compare.add_argument('--voltage', type=float, required=True)
    compare.add_argument('--time-column', default='Timestamp(ms)')
    compare.add_argument('--current-column', default='Current(uA)')
    compare.add_argument('--time-unit', choices=('s','ms','us','ns'), default='ms')
    compare.add_argument('--current-unit', choices=('A','mA','uA','nA'), default='uA')
    compare.add_argument('--start-s', type=float, default=5)
    compare.add_argument('--duration-s', type=float, default=60)
    compare.add_argument('--min-reduction-percent', type=float, default=0)
    return result


def main(argv=None):
    args = parser().parse_args(argv)
    for name in ('key', 'sdk', 'toolchain'):
        setattr(args, name, getattr(args, name).expanduser().resolve())
    if getattr(args, 'build_dir', None) is not None:
        args.build_dir = args.build_dir.expanduser().resolve()
    folder = None
    event = {'started_utc': stamp(), 'action': args.command,
             'provenance': 'AquaTap bench CLI; attach the actual Hapimatic transcript separately'}
    try:
        if args.command != 'status':
            if args.run is None:
                raise ValueError('Choose an explicit --run name to keep the evidence from this iteration together')
            folder = run_directory(args.run)
        event['git_commit'] = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=REPO, text=True).strip()
        event['git_dirty'] = bool(subprocess.check_output(['git', 'status', '--porcelain'], cwd=REPO, text=True).strip())
        event['runner_sha256'] = sha256(Path(__file__))
        result = globals()[args.command.replace('-', '_')](args, folder)
        event.update(status='passed' if result.get('checks_passed', True) else 'failed', result=result)
        print(json.dumps(result, indent=2, allow_nan=False))
        return 0 if event['status'] == 'passed' else 1
    except (Exception, SystemExit) as error:
        event.update(status='failed', error=str(error))
        print(json.dumps({'error': str(error), 'run': str(folder) if folder else None}), file=sys.stderr)
        return 1
    finally:
        if folder is not None:
            event['finished_utc'] = stamp()
            with (folder / 'events.jsonl').open('a', encoding='utf-8') as journal:
                journal.write(json.dumps(event, allow_nan=False) + '\n')


if __name__ == '__main__':
    raise SystemExit(main())
