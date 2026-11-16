# PPK2 baseline capture: AquaTap 7.0.3

## Baseline identification

- Board: Seeed XIAO nRF52840 Sense
- Firmware: 7.0.3, slot 0 Active / Confirmed / Bootable (operator report)
- Profile: baseline, `low_power_profile=false`
- IMU settings: 20 ms sample period, 400 mg threshold, 250 ms hold, 500 ms cooldown
- Capture purpose: whole-board current at the 5 V input, before any optimized firmware is built or installed

## Measurement status

- PPK2: operator reports a real capture was performed; the PPK2 was not enumerated by the earlier Windows preflight query
- Power Profiler mode: Source meter (operator report)
- Phone: disconnected (operator report)
- Board: stationary (operator report)
- Output voltage: 5.0 V (operator report)
- Capture sampling rate: native metadata confirms 100,000 samples/s; the CSV is a selected 10 s interval
- Physical setup: operator reported hardware ready; actual wiring and output status are operator-confirmed, not independently observed
- Settling: 40 seconds (operator report)
- Acquisition duration: 70 seconds (operator report)
- Stillness / 40 s settling: operator report; these conditions cannot be verified from the files alone
- Actual acquisition duration: native file contains 15.01695 s, rather than the reported 70 s
- Native `.ppk2`: imported byte-for-byte from Downloads/baseline.ppk2
- PPK2 CSV: imported byte-for-byte from Downloads/baseline.csv; timestamp range 5016.95-15016.95 ms (10 s)
- Power Profiler screenshot and settings: missing
- Current measurements/report: preliminary 10 s mean 3373.040 uA, peak 16596.572 uA; not ready for the planned 60 s comparison

The earlier `imported-stationary-saleae.csv` remains labeled as a Saleae import and is excluded from all power metrics. Its original failed inspection is preserved in `baseline-analysis-before-ppk-import.json`.

The new native PPK2 file uses format version 2, with six-byte frames as documented in Nordic's Power Profiler source (`src/globals.ts`). Every one of the 1,000,001 exported CSV current samples matches its timestamp-indexed native frame within the CSV's three-decimal rounding. File hashes, metadata and preview metrics are in [baseline-analysis.json](baseline-analysis.json). Reproduce with `python docs/evidence/power/2026-11-16-baseline-7.0.3/inspect_baseline.py` from the repo root.

Keep these files as a preliminary powered-board capture. The planned method still needs a fresh 70 s baseline recording after 40 s settling, with the entire CSV exported, a settings screenshot, and later a matched optimized recording. Keep baseline 7.0.3 installed until that recording is checked. Voltage, firmware identity and physical setup are operator-reported; the native metadata verifies the sample rate but does not store supply voltage.
