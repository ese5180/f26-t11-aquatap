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

In PowerShell, with repository and build paths containing no spaces:

```powershell
$zephyrWorkspace = 'C:/Users/reide/zephyrproject'
$aquatapRepo = 'C:/Users/reide/OneDrive/Desktop/Penn/ESE_5180/IoT_Venture_Project'
& "$zephyrWorkspace/.venv/Scripts/Activate.ps1"
Set-Location $zephyrWorkspace
west build -p always -b nrf52840dk/nrf52840 -d "$aquatapRepo/build/bringup" "$aquatapRepo/firmware"
```

Build output is ignored by Git. On another computer, change the two paths.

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
