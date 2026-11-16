# Checkoff 2 PPK2 evidence

The 2026-11-16 run includes native PPK2 files, CSV exports, a screenshot, validation, and comparison reports:

- [7.0.3 baseline files and metrics](2026-11-16-baseline-7.0.3/)
- [7.0.4 low-power files and reports](2026-11-16-optimized-7.0.4/)

The operator designated the screenshot as ground truth for the optimized 10 s window. It shows 2.47 mA average, 14.95 mA maximum and 24.69 mC charge. Compared with the baseline CSV (3373.040 uA mean), the screenshot implies 2469 uA mean and a 26.80% reduction at the operator-reported 5.0 V.

The supplied optimized native/CSV files match each other at 100 kS/s, but the requested 0-10 s CSV window gives 3383.844 uA mean and a 0.32% increase. This conflict remains recorded; see both `power-comparison-10s.json` and `screenshot-ground-truth-comparison.json`. The screenshot does not show firmware identity, voltage, sampling rate, or time offset. The native files are 15.01695 s (baseline) and 18.44223 s (optimized), shorter than the documented 70 s acquisition. Repeat longer matched captures and collect functional D3/motion-wake/BLE reconnect/signed-update evidence before claiming low-power success.


The session visible transcript excerpt and build/flash journal are saved with the [7.0.4 power run](../hapimatic/power-checkoff-2-20261116/).