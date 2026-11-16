# IMU bench evidence

The original Saleae recordings are now saved here:

- [stationary.sal](stationary.sal): the recording labeled stationary.
- [moving.sal](moving.sal): the recording labeled moving.
- [capture-receipt.json](capture-receipt.json): file hashes and capture metadata.

The operator exported [stationary.csv](stationary.csv) and
[moving.csv, saved here as motion.csv](motion.csv) from Logic 2. These files
contain relative seconds and digital channels 0-3. The originals remain in
Downloads. Copies were checked against their SHA-256 hashes, and both native
recordings passed archive integrity checks. Git keeps the raw recordings,
CSVs and UART text without changing their line endings.

## Measured GPIO results

Both recordings cover **10.061824 seconds** with a configured **4 MS/s**
digital rate. The [stationary report](stationary.json) and
[moving report](motion.json) both pass the timing checker.

| Measurement | Stationary | Moving |
| --- | --- | --- |
| Sample pulses | 503 | 503 |
| Median interval | 20.01875 ms | 20.01875 ms |
| 95th-percentile interval | 20.04975 ms | 20.04950 ms |
| Longest read pulse | 0.47000 ms | 0.47025 ms |
| Motion output rises | 0 | 14 |
| Complete motion pulse durations | None | 260.22825-260.28500 ms |
| Minimum motion rising-edge spacing | No events | 500.46525 ms |
| Maximum read-complete to motion delay | No events | 0.00900 ms |
| Fault marker | Always low | Always low |

The last moving pulse continues past the end of the recording. Thirteen
complete pulses were available for the hold-time measurement; all 14 rising
edges were used for the event and response checks.

## Decoded sensor reports

[analyze_uart.py](analyze_uart.py) decodes CH3 at 115200 baud, 8N1,
non-inverted, sampling at each bit's center. Its decoder was checked with all
256 byte values, a bad stop bit, and a frame cut off by the recording boundary.
The hardware data decoded with **zero framing errors** in both recordings.

- Stationary: [UART text](stationary-uart.txt) and [checks](stationary-uart.json),
  with 502 complete sample records and a partial final line. No triggers; the
  maximum reported axis change was 64 mg.
- Moving: [UART text](motion-uart.txt) and [checks](motion-uart.json), with
  503 complete sample records and 14 accepted triggers. Their reported axis
  changes range from 420 to 1262 mg, all above the 400 mg threshold.

Each recording includes five copies of the startup configuration report:
WHO_AM_I `0x6A`, CTRL1_XL `0x48`, CTRL2_G `0x02`; the latter has zero gyro ODR
bits. The reported software period is 20 ms, threshold 400 mg, hold 250 ms and
cooldown 500 ms. Every complete sample reports error zero. Successive
acceleration values match the reported deltas, event counters match triggers,
and threshold/cooldown/hold decisions match a replay of the policy after
allowing for unknown state at the start of a recording. All 14 UART triggers
match the 14 GPIO output rises. These are firmware reports of startup register
readback, not a direct recording of internal I2C traffic or absolute sensor
calibration.

## Reproduce the analysis

From the repository root:

```text
python tools/verify_imu_capture.py docs/evidence/imu/stationary.csv --expect-events none --report docs/evidence/imu/stationary.json
python tools/verify_imu_capture.py docs/evidence/imu/motion.csv --expect-events some --report docs/evidence/imu/motion.json
python docs/evidence/imu/analyze_uart.py
```

The [checkoff guide](../../imu-checkoff-1.md) gives the requirements and bench
procedure. Still needed: the confirmed firmware version/image state, board
ID, Hapimatic transcript, screenshots for presentation, and physical fault
testing if claiming IMU-06. PPK2 results belong to the separate low-power
checkoff; none are claimed here.

Record the board ID, Git commit, firmware version, signing-key fingerprint,
tool versions, wiring, sampling settings, capture duration and BLE connection
state. Replace the pending status with observed results only after the bench
run. Synthetic traces from the analyzer's tests are not checkoff evidence.
