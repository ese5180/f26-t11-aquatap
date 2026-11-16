# AquaTap IMU task for a real Hapimatic session

Read `docs/imu-checkoff-1.md` and `hapimatic/README.md`. Validate requirements
IMU-01 through IMU-06 using the actual XIAO nRF52840 Sense and Saleae. The
current manual captures already pass timing/UART analysis; review them as
reference and label any reuse as imported data. Run the new bench workflow
inside this Hapimatic session and preserve its transcript.

1. Run `python tools/bench.py status --probe-saleae` on the machine attached
   to the instruments. Inspect the SDK, trusted key, board and real Saleae
   device. Report missing tools/bridge access before claiming any hardware
   work. Choose an unused `--run` name for this iteration.
2. Review the existing code against the requirements. Fix problems if found,
   run the appropriate Python/native tests, and commit real changes. Keep
   the existing signed update/recovery path and board key.
3. Use `bench.py build --profile baseline --version ...` with global `--run`,
   `--sdk` and `--key` as needed. Keep baseline power work ahead of the idle
   update. On newer boards choose increasing versions above the current one.
4. Ask the operator to expose the XIAO UF2 drive by double-tapping reset.
   Read its `INFO_UF2.TXT`; use `bench.py flash` with the correct mount and
   exact Board-ID. Save the actual flash result. Obtain a phone screenshot
   of the version and Active/Confirmed state; a completed copy alone does
   not establish boot or image confirmation.
5. Confirm wiring: Saleae GND to GND, CH0-D0, CH1-D1, CH2-D2, CH3-D6/TX.
   Tell the operator to leave the board still, then run a live `capture
   --label stationary`. Tell them when to move/tap it and run a live
   `capture --label motion`. Use a real device only and supported sample rates.
6. Run `bench.py analyze` in that run. Inspect GPIO timing and decoded
   acceleration/configuration reports. If anything fails, preserve the
   failure and fix it in a new iteration rather than weakening a requirement
   or replacing the input with synthetic data.
7. Update the README with observed values and links, preserving limitations.
   Save the actual Hapimatic session export/screenshots beside the run's
   events, raw captures, reports, manifest and image state. Commit evidence.

This bench target is a sample-to-sample motion detector: +/-4 g and 104 Hz
sensor ODR; 20 ms acquisition; any-axis change >=400 mg; 250 ms hold; 500 ms
cooldown; healthy fault marker low. It is not a validated swimming classifier.
Do not claim physical fault testing unless it was actually performed.
