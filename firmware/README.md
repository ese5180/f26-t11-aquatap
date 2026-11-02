# AquaTap firmware

Breadboard prototype for the **Nordic nRF52840 DK (PCA10056)**. The board
target is `nrf52840dk/nrf52840`; this configuration is not for the XIAO board.

## Current milestone

- LED1 toggles every 500 ms as a heartbeat.
- BUTTON1 produces one log message per debounced press (30 ms debounce).
- Console logs use the DK's debug-probe virtual COM port at **115200 8N1**.
- No external sensor or motor is required for this milestone.

## Toolchain

Use the existing ESE 5180 Zephyr workspace. Development baseline:

- Zephyr `f80761e49401497b5ee64ee9732dc2791055ec52` (4.4.99 development tree).
- Zephyr SDK 1.0.1, west 1.5.0, and CMake 3.28 or newer.

Keep the team on the same Zephyr revision. The firmware lives in this repo;
Zephyr and its modules remain in the external west workspace.

## Build on Windows

Open PowerShell in the repository root. Replace the workspace placeholder with
your existing Zephyr workspace path; repository and build paths must contain no spaces.

```powershell
$zephyrWorkspace = 'C:/path/to/your/zephyrproject'
$aquatapRepo = (Get-Location).Path
& "$zephyrWorkspace/.venv/Scripts/Activate.ps1"
Set-Location $zephyrWorkspace
west build -p always -b nrf52840dk/nrf52840 -d "$aquatapRepo/build/bringup" "$aquatapRepo/firmware"
```

Build output is ignored by Git. The repository path is taken from the current directory.

## Flash and verify on the bench

Connect the nRF52840 DK's **debug-probe USB connector**. Verify the selected
probe belongs to this DK before flashing; disconnect other development boards
if necessary. Then, from the same activated shell:

```powershell
west flash -d "$aquatapRepo/build/bringup"
```

Open the probe's COM port at 115200 8N1, reset the DK, and check:

1. The `AquaTap: nRF52840 DK board bring-up` startup message appears.
2. LED1 blinks continuously.
3. Each BUTTON1 press logs once, including after holding and releasing it.

A successful build does not establish that these hardware checks passed.

## Source layout

- `src/main.c`: application startup and cooperative 10 ms loop.
- `src/board_io.c`: heartbeat and debounced button input using board aliases.
- `include/`: application interfaces.

## Alert policy

`src/alert.c` contains the hardware-independent alert state machine. It is
compiled into the application but is not yet called by the board bring-up loop;
the next chunk will connect sensor input and haptic output interfaces.

Pass the previous state, distance in millimeters, measurement validity, and
sample age in milliseconds to `alert_update()`. Initialize the state to
`ALERT_SENSOR_FAULT`. Call on every application tick, even without a new sample,
so a disconnected sensor eventually faults. The sensor backend is responsible
for marking unusable measurements invalid.

| State | Entry condition | Retreat / recovery |
| --- | --- | --- |
| `CLEAR` | Fresh, valid distance above 1500 mm, with no retained warning | Enters `APPROACHING` at 1500 mm or closer |
| `APPROACHING` | Fresh, valid distance at or below 1500 mm and outside the near zone | Clears only above 1600 mm |
| `NEAR` | Fresh, valid distance at or below 750 mm | Leaves only above 850 mm |
| `SENSOR_FAULT` | Invalid measurement, negative sample age, or age of 500 ms or more | A fresh valid measurement determines the new state |

Escalation is immediate, including a jump from `CLEAR` to `NEAR`. The 100 mm
retreat hysteresis avoids flickering between warnings when measurements jitter.
A large retreat can go directly from `NEAR` to `CLEAR`. Fault detection takes
priority over every distance zone. These are initial tabletop-demo values, not
validated swimming thresholds; constants live in `include/alert.h`.

### Test the policy without a board

From the activated Zephyr workspace, using the paths above:

```powershell
west build -p always -b qemu_cortex_m3 -d "$aquatapRepo/build/alert-tests" "$aquatapRepo/firmware/tests/alert"
west build -d "$aquatapRepo/build/alert-tests" -t run
```

QEMU must be installed and discoverable. If configuration cannot find it, append
`-DQEMU="C:/Program Files/qemu/qemu-system-arm.exe"` to the build command, adjusted
for your installation. The run target uses that cached executable.

Expect six passing tests and `PROJECT EXECUTION SUCCESSFUL`. The tests cover
inclusive thresholds, retreat hysteresis, large distance changes, stale/invalid
and future-dated samples, recovery, and jitter around both thresholds. They
exercise the same `src/alert.c` used by the firmware; they do not test GPIOs or
physical sensors. If QEMU stays open after the summary, exit with Ctrl+A then X.
