# Hapimatic workflow evidence

The bench runner saves one folder per `--run`, with its action journal,
build artifacts/logs, recordings and reports. Keep the **actual Hapimatic
session export or screenshots** with the corresponding run. The CLI journal
alone does not prove that it was launched from Hapimatic.

## Preparation review

[preparation-review](preparation-review/) was run while building this
integration in ChatGPT. It imported the existing manual Saleae exports and
reran the GPIO/UART checks. Those checks pass, and the journal labels the
files as imports. It is **not a Hapimatic session or a new live capture**.
No PPK2 data or boot confirmation is claimed by this review.

- [Action journal](preparation-review/events.jsonl)
- [IMU summary](preparation-review/imu-summary.json)
- [Stationary GPIO report](preparation-review/stationary-gpio.json)
- [Moving GPIO report](preparation-review/motion-gpio.json)
- [Stationary UART report](preparation-review/stationary-uart.json)
- [Moving UART report](preparation-review/motion-uart.json)

The local Python suite covers the bench runner with offline device fixtures;
those fixtures are kept out of this evidence folder. The real captures remain
available under [IMU evidence](../imu/). Setup/live-capture status and the
Linux host requirements are described in [the integration guide](../../../hapimatic/README.md).
