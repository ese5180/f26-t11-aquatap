"""Inspect the preserved preliminary PPK2 recording without claiming readiness.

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
        'analysis_status': 'preliminary_capture_too_short_for_planned_comparison',
        'comparison_ready': False,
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
        'preview_metrics_only': summarize_capture(
            ROOT / 'baseline.csv', voltage=5.0, start_s=0,
            duration_s=span, min_duration_s=0.001),
        'files': {name: {
            'bytes': (ROOT / name).stat().st_size,
            'sha256': hashlib.sha256((ROOT / name).read_bytes()).hexdigest(),
        } for name in ('baseline.csv', 'baseline.ppk2')},
        'required_next_step': 'Keep 7.0.3 installed; after 40 s settling record 70 s and export the entire recording for the planned matched 60 s comparison.',
        'limitations': [
            'This is a useful powered-board preview, not a completed before/after comparison.',
            'The native recording is about 15 s, while its CSV is a 10 s subset.',
            'The files do not independently prove firmware identity, supply voltage, wiring, phone state, stillness or 40 s settling.',
            'Power Profiler settings screenshot and optimized measurements are still missing.',
        ],
    }
    (ROOT / 'baseline-analysis.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({
        'native_duration_s': report['native']['duration_s'],
        'csv_duration_s': span,
        'average_uA': report['preview_metrics_only']['average_uA'],
        'peak_uA': report['preview_metrics_only']['peak_uA'],
        'all_csv_current_samples_match_native': True,
        'comparison_ready': False,
    }, indent=2))


if __name__ == '__main__':
    main()
