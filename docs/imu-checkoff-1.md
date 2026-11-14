# Checkoff 1: onboard IMU motion feature

This bench feature uses the XIAO nRF52840 **Sense** onboard LSM6DS3TR-C.
It implements the manual's peripheral feature. The Hapimatic session, physical
flash and Saleae measurements must still be performed and recorded; writing
code in this chat is not evidence that those hardware steps happened.

## Requirements defined before implementation

| ID | Proposed bench requirement | Verification |
| --- | --- | --- |
| IMU-01 | Configure the real accelerometer for +/-4 g and 104 Hz; gyro off; read configuration back | Startup register report and real sample values |
| IMU-02 | Acquire at a nominal 20 ms software interval | Saleae D0 rising-edge intervals: median 18-22 ms, p95 <=30 ms |
| IMU-03 | Trigger when the absolute change between consecutive fresh samples is >=400 mg on any axis; first sample only establishes a baseline | Motion policy tests, raw sample report and D1 output |
| IMU-04 | Hold the motion output for 250 ms; at least 500 ms between accepted events | Saleae D1 pulse lengths 250-280 ms and rising-edge separation >=500 ms |
| IMU-05 | Set the event output within 2 ms after finishing the triggering sample read; keep acquisition under 10 ms | D0 falling edge to D1 rising edge; D0 high pulse width |
| IMU-06 | Sensor/read/output failures clear motion and assert a separate fault indication; invalid/stale input requires a fresh baseline | Error handling and policy tests; physical fault evidence remains pending |

mg means one thousandth of g. This is a change-in-acceleration detector, not a
total-acceleration threshold or a validated swimming/turn classifier. A static
1 g gravitational reading must not trigger an event. The 104 Hz sensor output
rate and 50 Hz software acquisition rate are different measurements.

These are proposed tabletop acceptance targets, not thresholds supplied by
the manual. Check that they suit the demonstration before hardware checkoff.
