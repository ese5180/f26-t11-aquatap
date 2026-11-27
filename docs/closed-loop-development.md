# Closed Loop Development Feature Set

The manual requires two AI/Hapimatic hardware workflows: at least one peripheral
feature validated with Saleae, and a low-power feature with before/after PPK2
measurements. [Checkoff 1's IMU implementation](imu-checkoff-1.md) and
[checkoff 2's idle mode and PPK2 procedure](low-power-checkoff-2.md) are now
provided. The physical demonstrations remain pending. The automation
below supports those workflows; passing CI alone does not complete them.

The [Hapimatic integration](../hapimatic/README.md) now includes setup scripts,
agent task prompts and `tools/bench.py` for journaled build/USB flash/Saleae
capture/analysis steps. The original manual IMU recordings pass analysis;
the actual Hapimatic session and PPK2 measurements still need to be recorded.

## Implemented development checks

| Feature | Implementation | Evidence |
| --- | --- | --- |
| Local feedback | `python tools/check.py` runs the existing Python diagnostics tests and checks whitespace | Timestamped logs and `summary.json` in `build/checks/` |
| Git hook | Optional `.githooks/pre-push` runs the same fast checks | A failing test blocks a normal local push |
| CI | `.github/workflows/closed-loop.yml` runs on pushes, pull requests and manual dispatch | Windows/Linux diagnostics results and uploaded artifacts |
| Executed firmware policy tests | `tools/check.py --zephyr` runs the existing alert and update/health C tests with Twister | Twister JSON/JUnit reports; missing, skipped and failed suites fail the check |
| Remote observation | Existing fleet profile records health metrics, reset reasons and flash-backed coredumps | Device-specific Memfault report with matching ELF symbols; see [FLEET.md](../aquatap_ble/fota/FLEET.md) |
| Signed deployment and recovery | Existing FOTA build and packaging validate the board-specific signature and configuration | `manifest.json`, Device Manager image state and physical acceptance logs; see [FOTA README](../aquatap_ble/fota/README.md) |
| Motion and inactivity policies | Native GCC/Clang runs the actual wearable C policies | `tools/test_motion.py`, `tools/test_power.py` and `build/*-tests/result.log` |
| Low-power measurements | `tools/compare_power.py` integrates actual PPK2 CSV exports | Matched before/after windows and JSON reports; real captures are still required |

CI uses the NCS v3.4.0 toolchain container by digest and initializes the matching
v3.4.0 SDK sources. It executes the two hardware-independent C policies under
QEMU. The older DK prototype in `firmware/` and the XIAO application in
`aquatap_ble/` remain separate applications. Running the DK's alert policy does
not connect that policy to the XIAO's BLE demo.
CI also compiles/packages both XIAO IMU/low-power profiles with a compile-only
key. It does not flash a device or measure hardware power consumption.

## Run locally

From the repository root, in either Command Prompt or PowerShell:

```text
python tools/check.py
```

For a standalone checkout without a course/Hapimatic hook dispatcher, optionally
set `git config --local core.hooksPath .githooks`. A repo-local hooksPath overrides
a global dispatcher: on a managed Hapimatic machine, use its hook chaining
instructions instead. If this local setting was added over that dispatcher,
`git config --local --unset core.hooksPath` restores the inherited setting.
Local hooks can be bypassed; a repository maintainer should make the CI checks
required in the branch rules before relying on them as a merge gate.

For both C test suites, use Python from your activated Zephyr/NCS environment,
with the matching toolchain and QEMU available:

```text
python tools/check.py --zephyr --zephyr-base C:/path/to/sdk/zephyr
```

For a long Windows checkout path, add `--twister-outdir C:/short/build/path`
with a writable directory. Twister creates deeply nested build paths. When
this option is used, its JSON/JUnit reports remain in that directory; the
check summary and console log still go in `build/checks/`.

On Linux, `--platform native_sim/native/64` is also supported. The script never
downloads dependencies, generates keys, flashes a board, or activates a cloud
release. A full run requires the SDK sources and modules to be installed first.
Each run keeps its own logs; `summary.json` records the commit, executed steps,
and overall status. Commit the change before collecting final checkoff evidence
so the recorded commit identifies the exact tested source.

## Additional OTA/fleet feedback-loop exercise

1. Record a XIAO's device ID, firmware version, flash layout and signing-key
   identity. Use a device on the current layout and retain its working image.
2. Reproduce one controlled bench failure. For a diagnostic capture use the
   existing fleet commands and collection procedure, including the exact ELF
   symbols. A deliberate `CRASH` is a transport/capture demonstration; it is
   not evidence of an application bug being fixed.
3. For an actual defect, add a regression test that fails on the old behavior.
   Save the failed test output, implement the fix, and rerun the same test plus
   the existing suites. Preserve the failing and passing commits or patches.
4. Push a branch and save the passing CI run and its test artifacts. CI does
   not sign releases or possess a board's private key.
5. Bump `aquatap_ble/VERSION` when the change affects the XIAO firmware. Build
   using the board's existing key with `aquatap_ble/fota/build.ps1 -Fleet`.
   Retain the packaging manifest and upload the exact ELF and signed payload
   through the existing cloud/phone workflow.
6. Install in **Test** mode and follow the existing FOTA acceptance procedure.
   Verify the new version, self-confirmation, continued LED control, telemetry
   and the corrected behavior. Record the device ID and release together.
7. Run the documented reversion, signature rejection and interrupted-transfer
   cases on the physical boards. Keep the serial logs and image-state evidence.

## Hardware work still required

The automated checks exercise policy code and artifact validation. They do not
exercise an ultrasonic transducer, IMU, physical haptic motor, pool operation,
BLE DFU, or a real MCUboot swap. Those require physical acceptance evidence.
The peripheral drivers and a simulated-wall-echo HIL fixture are still planned
in SRS-08; they are not implemented by this CI workflow. Keep the T1–T16 hardware
checklist in the FOTA documentation open until the corresponding board tests
have actually been recorded. The course's exact checkoff rubric should be
checked against this implementation before claiming the whole milestone.
