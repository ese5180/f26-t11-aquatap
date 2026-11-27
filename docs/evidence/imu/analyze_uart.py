"""Reproduce the 115200 8N1 UART analysis of the saved hardware CSV exports.

Run: python docs/evidence/imu/analyze_uart.py
Outputs decoded UART text and JSON checks beside the original recordings.
Only complete frames/lines are checked; an end-of-capture partial line is
retained in the text and reported separately. These are firmware reports,
not an independent calibration or capture of the internal I2C bus.
"""
import bisect
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BIT = 1 / 115200


def decode_8n1(changes, end):
    times = [t for t, _ in changes]
    def at(t):
        return changes[bisect.bisect_right(times, t) - 1][1]
    values, starts = [], []
    next_frame = 0.0
    framing_errors = 0
    for index in range(1, len(changes)):
        t, level = changes[index]
        if level != 0 or changes[index - 1][1] != 1 or t < next_frame:
            continue
        if t + 9.5 * BIT > end:
            break
        if at(t + 0.5 * BIT) != 0 or at(t + 9.5 * BIT) != 1:
            framing_errors += 1
            continue
        value = sum(at(t + (bit + 1.5) * BIT) << bit for bit in range(8))
        values.append(value)
        starts.append(t)
        next_frame = t + 9.75 * BIT
    return bytes(values), starts, framing_errors


def analyze(name, root=ROOT):
    root = Path(root)
    source = root / (name + '.csv')
    changes, digital = [], []
    end = 0.0
    with source.open(encoding='utf-8-sig', newline='') as stream:
        for row in csv.DictReader(stream):
            t = float(row['Time [s]'])
            level = int(row['Channel 3'])
            if not changes or changes[-1][1] != level:
                changes.append((t, level))
            digital.append((t, int(row['Channel 1'])))
            end = t
    raw, starts, framing_errors = decode_8n1(changes, end)
    text = raw.decode('ascii', errors='replace')
    (root / (name + '-uart.txt')).write_bytes(raw)
    samples, configurations, unknown = [], [], []
    offset = 0
    for line in text.splitlines(keepends=True):
        complete = line.endswith('\n')
        line_start = starts[offset] if offset < len(starts) else None
        offset += len(line)
        content = line.strip()
        if not complete:
            continue
        if content.startswith('IMU,'):
            fields = content.split(',')
            if len(fields) != 11:
                unknown.append(content)
                continue
            numbers = [int(field) for field in fields[1:]]
            samples.append({'capture_s': line_start, 'uptime_ms': numbers[0],
                            'xyz_mg': numbers[1:4], 'delta_mg': numbers[4],
                            'triggered': numbers[5], 'active': numbers[6],
                            'event_count': numbers[7], 'read_us': numbers[8],
                            'error': numbers[9]})
        elif content.startswith('IMUCFG,'):
            configurations.append({key: int(value, 0) for key, value in
                                   (field.split('=') for field in content.split(',')[1:])})
        elif content:
            unknown.append(content)
    errors = []
    if framing_errors:
        errors.append(f'{framing_errors} UART framing errors')
    if unknown:
        errors.append('Unexpected or malformed complete UART lines')
    if not samples or not configurations:
        errors.append('Missing real sample/configuration reports')
    delta_mismatches = []
    last_trigger_ms = None
    policy_mismatches = []
    for current in samples:
        now = current['uptime_ms']
        # The previous event before the capture can affect the first 500 ms.
        # After that, or after the first observed trigger, state is known.
        if last_trigger_ms is not None or now >= samples[0]['uptime_ms'] + 500:
            expected_trigger = current['delta_mg'] >= 400 and (
                last_trigger_ms is None or now - last_trigger_ms >= 500)
            if current['triggered'] != int(expected_trigger):
                policy_mismatches.append(now)
        if current['triggered']:
            last_trigger_ms = now
        if last_trigger_ms is not None or now >= samples[0]['uptime_ms'] + 250:
            expected_active = last_trigger_ms is not None and now - last_trigger_ms < 250
            if current['active'] != int(expected_active):
                policy_mismatches.append(now)
    if policy_mismatches:
        errors.append('Trigger/hold reports do not match a replay of the configured motion policy')
    for previous, current in zip(samples, samples[1:]):
        expected_delta = max(abs(a - b) for a, b in zip(previous['xyz_mg'], current['xyz_mg']))
        if current['delta_mg'] != expected_delta:
            delta_mismatches.append(current['uptime_ms'])
        expected_count = min(0xffffffff, previous['event_count'] + current['triggered'])
        if current['event_count'] != expected_count:
            errors.append('Event counter does not match the trigger records')
    if delta_mismatches:
        errors.append('Reported delta does not match successive acceleration samples')
    for config in configurations:
        if config.get('whoami') != 0x6a or config.get('ctrl1', 0) & 0xfc != 0x48 or config.get('ctrl2', 255) & 0xf0 != 0:
            errors.append('Startup IMU register report does not match the intended configuration')
        for key, value in {'period_ms': 20, 'threshold_mg': 400, 'hold_ms': 250, 'cooldown_ms': 500}.items():
            if config.get(key) != value:
                errors.append('Runtime settings differ from the baseline profile')
    if any(record['error'] for record in samples):
        errors.append('Firmware reported an IMU/policy/output error')
    triggered = [record for record in samples if record['triggered']]
    if any(record['delta_mg'] < 400 for record in triggered):
        errors.append('A trigger below 400 mg was accepted')
    if any(b['uptime_ms'] - a['uptime_ms'] < 500 for a, b in zip(triggered, triggered[1:])):
        errors.append('UART trigger records violate the cooldown')
    gpio_rises = [t for (before_t, before), (t, level) in zip(digital, digital[1:]) if before == 0 and level == 1]
    if len(triggered) != len(gpio_rises):
        errors.append('Complete UART trigger count differs from recorded GPIO rising-edge count')
    line_delays = [(sample['capture_s'] - edge) * 1000 for sample, edge in zip(triggered, gpio_rises)]
    if any(delay < 0 or delay > 20 for delay in line_delays):
        errors.append('UART trigger lines do not follow their GPIO rising edges within one sample interval')
    summary = {'capture': name + '.csv', 'sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
               'uart': '115200 baud, 8N1, non-inverted, LSB first; sampled at bit centers',
               'decoded_bytes': len(raw), 'framing_errors': framing_errors,
               'complete_sample_records': len(samples), 'configuration_reports': len(configurations),
               'startup_register_report': configurations[0] if configurations else None,
               'accepted_triggers': len(triggered), 'gpio_motion_rises': len(gpio_rises),
               'max_delta_mg': max((record['delta_mg'] for record in samples), default=None),
               'axis_min_mg': [min(record['xyz_mg'][axis] for record in samples) for axis in range(3)] if samples else [],
               'axis_max_mg': [max(record['xyz_mg'][axis] for record in samples) for axis in range(3)] if samples else [],
               'trigger_deltas_mg': [record['delta_mg'] for record in triggered],
               'min_trigger_spacing_ms': min((b['uptime_ms'] - a['uptime_ms'] for a, b in zip(triggered, triggered[1:])), default=None),
               'max_gpio_to_uart_line_ms': max(line_delays, default=None),
               'trailing_partial_line': bool(text) and not text.endswith('\n'),
               'policy_replay_errors': len(policy_mismatches),
               'capture_duration_s': end, 'passed': not errors, 'errors': errors,
               'scope': 'Decoded firmware reports and GPIO agreement; not absolute sensor calibration, I2C waveforms, image confirmation or a Hapimatic session'}
    (root / (name + '-uart.json')).write_text(json.dumps(summary, indent=2) + '\n')
    return summary, samples, digital


if __name__ == '__main__':
    all_passed = True
    for name in ('stationary', 'motion'):
        summary, _, _ = analyze(name)
        print(json.dumps(summary, indent=2))
        all_passed = all_passed and summary['passed']
    raise SystemExit(0 if all_passed else 1)
