"""Inspect the PPK2 baseline using the operator-selected 10-second window.

Nordic format-v2 source: https://github.com/nordicsemi/pc-nrfconnect-ppk
src/globals.ts stores each frame as little-endian float32 current (uA)
plus two digital bytes. The source CSV is checked against every native frame.
"""
import csv
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
import zipfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[3] / 'tools'))
from compare_power import summarize_capture


def main():
    with zipfile.ZipFile(ROOT / 'baseline.ppk2') as archive:
        metadata = json.loads(archive.read('metadata.json'))
        if metadata['formatVersion'] != 2:
            raise ValueError('This inspector only handles PPK2 format version 2')
        raw = archive.read('session.raw')
    rate = metadata['metadata']['samplesPerSecond']
    if not isinstance(rate, (int, float)) or not math.isfinite(rate) or rate <= 0:
        raise ValueError('Invalid native sample rate')
    if len(raw) % 6:
        raise ValueError('Native capture ends with an incomplete sample frame')
    frames = len(raw) // 6
    first = previous = last = None
    maximum_rounding_difference = 0.0
    rows = 0
    with (ROOT / 'baseline.csv').open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        headers = reader.fieldnames
        for row in reader:
            timestamp = float(row['Timestamp(ms)'])
            current = float(row['Current(uA)'])
            if not math.isfinite(timestamp) or not math.isfinite(current):
                raise ValueError('CSV contains a nonfinite sample')
            if previous is not None and timestamp <= previous:
                raise ValueError('CSV timestamps are not strictly increasing')
            index = round(timestamp * rate / 1000)
            if not 0 <= index < frames or abs(timestamp - index * 1000 / rate) > 1e-6:
                raise ValueError('CSV timestamp does not map to a native frame')
            native_current = struct.unpack_from('<f', raw, index * 6)[0]
            difference = abs(native_current - current)
            if not math.isfinite(native_current) or difference > 0.000501:
                raise ValueError('CSV current differs from the native capture beyond 3-decimal rounding')
            maximum_rounding_difference = max(maximum_rounding_difference, difference)
            if first is None:
                first = timestamp
            previous = last = timestamp
            rows += 1
    if rows < 2:
        raise ValueError('CSV has fewer than two samples')
    span = (last - first) / 1000
    report = {
        'analysis_status': 'baseline_inspected_for_operator_selected_10s_window',
        'baseline_window_ready': True,
        'comparison_ready': False,
        'comparison_pending_reason': 'Optimized firmware measurements are not available yet',
        'comparison_window': {
            'start_s': 0, 'duration_s': 10, 'min_duration_s': 10,
            'selection': 'The operator accepted the existing 10 s export; the assignment manual does not specify a capture duration.',
            'comparison_cli_options': '--start-s 0 --duration-s 10 --min-duration-s 10',
        },
        'baseline_firmware': '7.0.3 (operator report; build/flash journal is separate)',
        'low_power_profile': False,
        'source': 'Operator-recorded Windows Power Profiler export, imported from Downloads',
        'supply_voltage_V': 5.0,
        'voltage_source': 'Operator-reported setting; native metadata does not contain voltage',
        'native': {
            'format_version': 2, 'samples_per_second': rate, 'frames': frames,
            'duration_s': (frames - 1) / rate, 'metadata': metadata,
            'frame_format_source': 'https://github.com/nordicsemi/pc-nrfconnect-ppk/blob/main/src/globals.ts',
        },
        'csv': {
            'headers': headers, 'rows': rows, 'first_timestamp_ms': first,
            'last_timestamp_ms': last, 'duration_s': span,
            'all_current_samples_match_native_after_export_rounding': True,
            'maximum_rounding_difference_uA': maximum_rounding_difference,
        },
        'baseline_metrics': summarize_capture(
            ROOT / 'baseline.csv', voltage=5.0, start_s=0,
            duration_s=10, min_duration_s=10),
        'files': {name: {
            'bytes': (ROOT / name).stat().st_size,
            'sha256': hashlib.sha256((ROOT / name).read_bytes()).hexdigest(),
        } for name in ('baseline.csv', 'baseline.ppk2')},
        'required_next_step': 'Build/sign/flash optimized 7.0.4 with the existing key, confirm the image, then collect a matching stationary/disconnected 10 s window after 40 s settling at the same reported 5 V and 100 kS/s settings.',
        'limitations': [
            'This is a baseline measurement, not a completed before/after comparison.',
            'The selected 10 s window is a short snapshot; use the same duration for the optimized measurement.',
            'The native recording is about 15 s, while its CSV is a 10 s subset.',
            'The files do not independently prove firmware identity, supply voltage, wiring, phone state, stillness or 40 s settling.',
            'Power Profiler settings screenshot and optimized measurements are still missing.',
        ],
    }
    (ROOT / 'baseline-analysis.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({
        'native_duration_s': report['native']['duration_s'],
        'csv_duration_s': span,
        'average_uA': report['baseline_metrics']['average_uA'],
        'peak_uA': report['baseline_metrics']['peak_uA'],
        'all_csv_current_samples_match_native': True,
        'baseline_window_ready': True,
        'comparison_ready': False,
    }, indent=2))


if __name__ == '__main__':
    main()
