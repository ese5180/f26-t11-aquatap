# PPK2 optimized capture: AquaTap 7.0.4

## Target profile

- Board: Seeed XIAO nRF52840 Sense
- Firmware: slot 0 version 7.0.4 Active / Confirmed / Bootable (operator phone report)
- Profile: low power, `low_power_profile=true`
- IMU settings: 20 ms sample period, 400 mg threshold, 250 ms hold, 500 ms cooldown
- Idle settings: 30 s timeout, 1000 ms advertising interval

## Matched capture conditions

Match the 7.0.3 baseline: PPK2 Source meter at 5.0 V, 100 kS/s, phone disconnected, board stationary, at least 40 s settling, then a 10 s Data logger recording. Keep CSV headers/units and export settings compatible with `baseline.csv` (`Timestamp(ms)`, `Current(uA)`, `D0-D7`). Analyze with `--start-s 0 --duration-s 10 --min-duration-s 10`.

- PPK2 output off and VOUT disconnected before USB flash: operator reported complete
- Phone image screen: slot 0 version 7.0.4 Active / Confirmed / Bootable (operator report)
- Phone disconnection during capture: instructed and operator supplied capture afterward; no independent capture-time proof
- PPK2 VOUT/GND setup after flash: optimized capture files supplied; physical wiring is operator-reported, not independently observed
- Output voltage and sampling rate: 5.0 V / 100 kS/s per instructed matched setup; CSV/native confirm 100 kS/s, voltage remains operator-reported
- Settling and 10 s capture: operator supplied native/CSV capture files; 10 s selected window analyzed
- Native duration: 18.44223 s at 100 kS/s
- Native PPK2: `optimized.ppk2`
- PPK2 CSV: `optimized.csv`; headers `Timestamp(ms)`, `Current(uA)`, `D0-D7`; 1,844,224 samples over 18.44223 s at 100 kS/s
- PPK2 native/CSV current samples: all match within 0.000501 uA export rounding
- Screenshot: `operator-uploaded-power-profiler.png`; shows a 10 s window, 2.47 mA average, 14.95 mA max and 24.69 mC charge, operator-designated as ground truth for optimized power; it conflicts with the supplied CSV window and does not show its time offset or instrument settings
- Separate settings screenshot: missing
- CSV comparison: `power-comparison-10s.json`; the selected CSV window gives a 0.32% increase and conflicts with the operator-designated screenshot
- Screenshot-ground-truth comparison: `screenshot-ground-truth-comparison.json`; 2.469 mA mean derived from 24.69 mC / 10 s, an apparent 26.80% reduction versus baseline; CSV conflict and screenshot limitations remain explicit
