# IMU bench evidence

The original Saleae recordings are now saved here:

- [stationary.sal](stationary.sal): the recording labeled stationary.
- [moving.sal](moving.sal): the recording labeled moving.
- [capture-receipt.json](capture-receipt.json): file hashes and capture metadata.

These were copied from the operator's Downloads folder. Both archive integrity
checks passed, and the saved copies match the originals. We still need raw
digital CSV exports and decoded UART readings to check the timing, sensor
configuration and motion behavior. No hardware timing pass is claimed yet.

Export the stationary recording as `stationary.csv` and the moving recording
as `motion.csv`, using digital channels 0-3 and capture-relative timestamps in
seconds. Save decoded UART, measurement reports and screenshots here too.
The [checkoff guide](../../imu-checkoff-1.md) gives the full procedure.

Record the board ID, Git commit, firmware version, signing-key fingerprint,
tool versions, wiring, sampling settings, capture duration and BLE connection
state. Replace the pending status with observed results only after the bench
run. Synthetic traces from the analyzer's tests are not checkoff evidence.
