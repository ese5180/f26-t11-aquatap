# AquaTap pitch deck and firmware implementation

Reviewed November 26, 2026 against `Aquatap Pitch Deck Final.pptx`, especially
slides 9-12, and the Desktop checkout on `feature/swim-sonar-haptics`.
This is a source-code review. The operator reports that the connected sonar and
haptic modules now respond; this session has not independently measured them.
Power optimization is outside the requested scope.

| Product goal | Existing Desktop implementation before this change | Result of this change / remaining work |
| --- | --- | --- |
| On-pod wall detection | UART sonar requests, checksum parser, median filtering, stale-data fault, auto-baud discovery | Preserved |
| No cue, slow pulse, fast pulse, turn buzz | DRV2605L driver, configurable distance zones, test cues, blue LED mirror, distinct no-sensor pattern | Preserved; pool thresholds and perception need trials |
| Lap count and turn timing | Sonar TURN followed by sustained CLEAR; 200-entry RAM log, elapsed time, 10-lap haptic milestone | Preserved estimates; existing `turn_ms` measures turn-cue onset to wall departure, not body-rotation duration |
| IMU strokes and turns | Separate accelerometer-only checkoff conflicts with sonar UART; swim profile does not acquire the IMU | Added 6-axis acquisition, raw logs, BLE snapshot, prototype stroke/turn candidates; pool classifier remains unvalidated |
| After-swim BLE sync | Encrypted GATT status, paged lap log, zone settings, session reset, test cues | Added encrypted motion snapshot; a consumer phone app is still absent |
| Secure firmware updates | MCUboot signatures, BLE SMP, trial acceptance, rollback checks, watchdog and recovery | Preserved; new application version 7.2.0 uses the existing board key |
| Pace, distance, spoken summaries | Lap timestamps provide inputs for splits; no complete app or pool-length configuration found | App, pool configuration, units, accessibility, and summaries still needed |
| Weekly reports and coach/family sharing | Optional Memfault diagnostics/cloud-update configuration exists | No subscription analytics or sharing product found |
| Session retention | Lap log in RAM | Persistent unsynced sessions and transfer acknowledgement still needed |
| Goggle-strap pod and sealed enclosure | CAD/design assets in hardware/enclosure | Mechanical concept exists; fit, sealing, acoustics and pool use need validation |

The root README still describes an older wall-beacon architecture and pricing.
The current swim firmware and enclosure concept follow the deck's self-contained
pulse-echo sonar direction, without a pool-wall beacon. Treat the deck and current
swim implementation as the product direction; reconcile the older requirements
before using that README as a specification.

## IMU acceptance evidence to collect

- Startup reports real WHO_AM_I/configuration readback and a successful sample.
- Stationary gravity, signed axis changes on tilt/rotation, fresh sample age,
  increasing samples, and no read errors.
- Sonar response, wall stage transitions, haptic cues and BLE access continue.
- Record mounted freestyle, breathing, push-offs, turns and wall rests before
  calibrating stroke/turn thresholds or claiming accurate swim metrics.

See `aquatap_ble/swim/README.md` for units, BLE byte layout, build commands and
bench procedure. No power-saving behavior was added.
