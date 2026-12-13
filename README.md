# ESE5180: IoT Venture

**Team Number:** 11

**Team Name:** AquaTap

| Team Member Name    | Email Address                  |
| ------------------- | ------------------------------ |
| Reider McFeely      | reiderm@engineering.upenn.edu  |
| Dimitris Deliakidis | ddelias@engineering.upenn.edu  |
| Aktilek Skakova     | skakova@engineering.upenn.edu  |
| Talal Ammache       | tammache@engineering.upenn.edu |

**GitHub Repository URL:** https://github.com/ese5180/f26-t11-aquatap

**GitHub Website URL:** https://ese5180.github.io/f26-t11-aquatap/

## Concept Development

### Product Function

#### Model 1 — Wearable with a wall-mounted beacon (original concept)

AquaTap detects the approaching pool wall and alerts a blind or low-vision swimmer with vibration, so they can swim laps without a human "tapper."

- **Wearable (built by the team):** a waterproof pod on the swim cap or goggle strap. It estimates distance to the wall from a 200 kHz ultrasonic signal and drives a haptic motor.
- **Wall beacon (purchased, off-the-shelf):** a generic underwater acoustic beacon mounted at the end of the lane. We are not designing or building the beacon; the wearable is designed around the beacon we buy.

Haptic cue sequence:

| Stage | Situation                | Cue                        |
| ----- | ------------------------ | -------------------------- |
| 1     | Normal swim              | None                       |
| 2     | Wall enters warning zone | Slow vibration             |
| 3     | Distance decreasing      | Faster vibration           |
| 4     | Prepare to turn or stop  | Strongest / continuous cue |

No camera, no tapper, no audio: the alert is silent and automatic.

#### Model 2 — Self-contained goggle-strap wearable (current prototype)

Stakeholder feedback emphasized simple setup and portability between pools. Switching to pulse-echo ranging removed the need for a wall-mounted beacon. Wall detection and vibration cues run on the wearable during the swim. Afterward, swimmers can sync completed lengths and turn timing to the AquaTap dashboard over Bluetooth Low Energy.

The current AquaTap prototype uses an onboard SEN0599 ultrasonic sensor to estimate distance to the pool wall from returning echoes and gives increasingly urgent vibration cues as the swimmer approaches.

### Target Market & Demographics

**Beachhead:** adaptive swim programs and university rec centers, for training and lap swim (not competition). Competition rules still require tappers for the most visually impaired classes; daily training is where the tapper bottleneck hurts most.

| Segment        | Who                                   | Notes                                                                                      |
| -------------- | ------------------------------------- | ------------------------------------------------------------------------------------------ |
| Primary user   | Blind and low-vision swimmers         | Recreational, fitness, and training athletes who want to swim laps without a tapper        |
| Secondary user | Adaptive swim coaches and instructors | Configure alerts through a BLE app; freed from tapping to actually coach                   |
| Buyer          | Organizations and individuals         | Adaptive sports programs, swim clubs, rec centers, rehab facilities; swimmers and families |

**Market sizing — pricing assumptions before and after the redesign**

- **Before (Model 1):** $199 estimated kit price for the wearable and a
  purchased wall beacon. The estimated prototype BOM was $70–100, pending
  confirmation of the beacon’s purchase price.
- **After (Model 2):** $189 proposed one-time price for the self-contained
  wearable. Core wall alerts are included. AquaTap+ is a proposed optional
  $5.99/month plan. 

| Market | Model 1 ($199 kit) | Model 2 ($189 wearable) | Basis |
| --- | ---: | ---: | --- |
| TAM | $214.92M | $204.12M | 1.08 million blind Americans [1]. Broad one-time hardware revenue ceiling. |
| SAM | $10.75M | $10.21M | Assumes 5% swim regularly or through a program, equivalent to 54,000 potential buyers. The 5% assumption still needs validation. |
| Year-1 SOM | $59,700 | $56,700 | Planning target of 300 units across approximately 30 organizations at 10 units each. |

These estimates cover one-time hardware sales. The optional $5.99/month
AquaTap+ subscription is excluded.

[1] NORC / JAMA Ophthalmology, US prevalence of visual acuity loss and blindness (2017 est.): 7.08M with vision loss, 1.08M blind.

**Competitive landscape:**

| Option               | How it works                                          | Automatic?    | Gap                                                              |
| -------------------- | ----------------------------------------------------- | ------------- | ---------------------------------------------------------------- |
| Human tapper         | Coach taps swimmer with a foam pole                   | No            | Needs a trained person every session; bad timing → injury or DQ |
| Samsung Blind Cap    | Coach presses app button → cap vibrates              | No            | Still coach-triggered; never sold commercially                   |
| Optic (Loughborough) | Wall unit + goggle wearable, bone-conduction audio    | Yes           | Student concept, not on market                                   |
| HydroSight           | Ultrasonic sensing, audio cue                         | Yes           | Licensing stage; audio only                                      |
| **AquaTap (Model 2)** | Goggle-strap wearable with onboard pulse-echo sonar and graded vibration cues | **Yes** | Designed for independent lap training, with no poolside installation required. |

### Stakeholders

We contacted 50 stakeholders across five groups, including blind and low-vision swimmers, coaches, pool operators, and adaptive swim programs. Our conversations focused on how swimmers receive wall cues today and what would make AquaTap practical for regular training.

| Stakeholder | Key feedback |
| --- | --- |
| **McGill aquatics staff** | Setup must be simple enough for everyday use, and the price needs to make sense compared with existing adaptive equipment. |
| **Northwest Association for Blind Athletes** | The device should work across rented pools, stay comfortable and secure, and give a consistent wall cue on every length. |
| **Swim England** | Asked about wall-detection accuracy, comfort over a full session, and the materials used in the device and strap. |
| **United States Association of Blind Athletes** | Raised backstroke compatibility and competition rules for electronic cues. |

**How the feedback shaped AquaTap.** We moved from a wearable paired with a wall-mounted beacon to a self-contained goggle-strap wearable with onboard sonar. The new design requires no poolside installation and is intended for independent lap swimming and training.

### System-Level Diagrams
#### Model 1 — Original wall-beacon concept
Two nodes: a wearable we design and build, and an off-the-shelf acoustic beacon we buy.

```mermaid
graph LR
    subgraph Wall beacon - purchased COTS
        B1["Underwater acoustic beacon<br/>~200 kHz, wall-mounted at lane end"]
    end

    subgraph Wearable swimmer device - built by team
        UT["Ultrasonic transducer<br/>(front-facing)"]
        IMU["IMU<br/>(accel + gyro)"]
        MCU["Nordic MCU<br/>Zephyr RTOS + BLE"]
        HD["Haptic driver"]
        LRA["Vibration motor (LRA)"]
        BAT["Li-Po battery"]
        PM["Power management<br/>(charger + regulation)"]
        UT --> MCU
        IMU --> MCU
        MCU --> HD
        HD --> LRA
        BAT --> PM
        PM --> MCU
        PM --> HD
    end

    APP["Coach / swimmer phone app"]
    CLOUD["Fleet management<br/>(OTA + telemetry)"]

    B1 -.->|acoustic link underwater| UT
    MCU -->|BLE: config + data| APP
    APP --> MCU
    APP -->|OTA images, device status| CLOUD
    CLOUD --> APP
```
#### Model 2 — Current pulse-echo prototype 
```mermaid
flowchart LR
    Wall["Pool wall"]

    subgraph Pod["AquaTap goggle-strap wearable"]
        Sonar["SEN0599 underwater sonar"]
        IMU["Onboard 6-axis IMU"]
        MCU["XIAO nRF52840 Sense<br/>Zephyr firmware"]
        Driver["DRV2605L haptic driver"]
        Motor["ERM vibration motor"]

        Sonar -->|Distance readings via UART| MCU
        IMU -->|Motion data| MCU
        MCU -->|Haptic commands via I²C| Driver
        Driver --> Motor
    end

    Wall <-->|Ultrasonic pulse and echo| Sonar
    MCU <-->|BLE settings and length-log sync| Dashboard["AquaTap browser dashboard"]
    MCU <-->|BLE diagnostics and firmware updates| Phone["nRF Connect Device Manager"]
    Phone <-->|Internet| Cloud["Memfault / nRF Cloud"]
```
### Security Requirements Specification

The security, hardware, and software requirements below capture the original Model 1 design. The Model 2 updates follow the original requirements.

- **SEC-01 Secure firmware updates:** Only firmware images signed with the team's key shall boot or install (MCUboot signature verification); unsigned or tampered images are rejected.
- **SEC-02 Rollback protection:** The bootloader shall reject firmware images older than the installed version.
- **SEC-03 BLE pairing:** Configuration over BLE shall require LE Secure Connections pairing; unauthenticated devices cannot change alert settings.
- **SEC-04 Debug lockdown:** Production units shall have the debug port (SWD / APPROTECT) disabled.
- **SEC-05 Beacon signal integrity:** Because the beacon is a generic purchased unit that cannot authenticate its signal, the wearable shall reject signals that don't match the configured beacon ID or frequency and timing, so another lane's beacon or a reflection can't trigger or suppress an alert.
- **SEC-06 Fail-safe:** If the beacon signal is lost or invalid, the wearable shall give a distinct "no signal" haptic pattern rather than going silent.
- **SEC-07 Data minimization:** The device shall store no personally identifying data; telemetry is limited to device health and session statistics.

### Hardware Requirements Specification

Draft targets, to be validated on the bench rig and in pool trials. The team builds the wearable only; the wall beacon is purchased.

- **HRS-01 Wearable form factor:** Mounts on a swim cap or goggle strap; target ≤ 40 g and a low-drag profile.
- **HRS-02 Waterproofing:** The wearable enclosure shall survive continuous submersion to 2 m (IP68 target) and pool chemicals.
- **HRS-03 Acoustic front end:** The wearable shall include a front-facing ultrasonic transducer and receive chain compatible with the purchased beacon's frequency (~200 kHz).
- **HRS-04 Ranging:** Detect the beacon from ≥ 5 m, with distance error ≤ ±0.3 m inside the warning zone.
- **HRS-05 Haptics:** An LRA driven by a dedicated haptic driver, strong enough to feel through a swim cap and adjustable in intensity.
- **HRS-06 Motion sensing:** A 6-axis IMU (accelerometer + gyroscope) for stroke, turn, and orientation context.
- **HRS-07 Processor and radio:** A Nordic MCU with BLE for configuration, data, and OTA updates.
- **HRS-08 Power:** Li-Po battery with charger and regulation; ≥ 2 h of continuous swim per charge.
- **HRS-09 Purchased beacon:** A commercial underwater acoustic beacon, wall-mounted at the lane end, powered by battery or external supply. Selection criteria: frequency compatible with HRS-03, pool-safe mounting, and cost that fits the $199 kit price.

### Software Requirements Specification

Draft targets. Wearable firmware runs Zephyr RTOS on the Nordic MCU.

- **SRS-01 Distance estimation:** Estimate distance to the wall from the beacon signal and update at ≥ 10 Hz.
- **SRS-02 Alert latency:** Deliver the haptic cue ≤ 200 ms after the wall enters a zone.
- **SRS-03 Graded cues:** Map distance to the four-stage cue sequence (none → slow → fast → turn/stop), with configurable zone distances.
- **SRS-04 BLE configuration:** Coaches and swimmers can set zone distances, vibration intensity, and the beacon ID from a phone app.
- **SRS-05 IMU filtering:** Use IMU data to suppress false alerts, such as during turns, push-offs, or rest at the wall.
- **SRS-06 OTA updates:** Support secure DFU over BLE (see SEC-01 and SEC-02).
- **SRS-07 Fleet management:** Report firmware version, battery state, and session statistics so a pool operator can manage multiple units.
- **SRS-08 Test coverage (planned):** Peripheral drivers (ultrasonic, IMU, haptic) shall have unit tests run in CI, and ranging-to-haptic behavior shall be verified on a hardware-in-the-loop rig with a simulated wall echo. These tests were not part of the XIAO checkoff session reported below.

### Model 2 Requirements Updates

The current prototype uses onboard pulse-echo sonar. The table records what changed from the original requirements and keeps the original IDs for reference.

| Original requirement | Model 2 update |
| --- | --- |
| SEC-05 and SEC-06 | The firmware validates sonar frames and treats stale or invalid readings as unavailable. The wearable gives a distinct vibration pattern when distance data is unavailable. |
| HRS-03 and HRS-04 | The onboard SEN0599 sonar estimates distance to the pool wall from returning echoes. The original 5 m range and ±0.3 m accuracy are targets that still need pool validation. |
| HRS-05 | The current prototype uses a DRV2605L driver and an ERM vibration motor. |
| HRS-09 | The purchased wall beacon applies to Model 1 only. |
| SRS-01 | The firmware estimates distance from wall echoes. The configured sonar sampling rate is 20 Hz. |
| SRS-04 | The AquaTap dashboard configures alert-zone distances over Bluetooth Low Energy. |
| SRS-05 | IMU-based stroke and turn detection is experimental. Using IMU data to reduce false alerts remains a development target. |
| SRS-07 | The Fleet + Swim firmware reports firmware version, USB power presence, device health, and swim-session metrics through Memfault. Battery state of charge remains a development target. |

#### Model 2 Battery Life and Chip-on-Board Estimate

With a 120 mAh battery, estimated runtime is about 6 hours at an assumed
average draw of 20 mA, or about 4 hours at 30 mA. These estimates use the
battery’s nominal capacity.

For a chip-on-board (COB) version using the same battery, the same
runtime estimates apply if average current draw stays the same. If the
redesign reduces average draw from 20 mA to 15 mA, estimated runtime
would increase from about 6 to 8 hours. The 15 mA figure is an example
for planning.


## Closed Loop Development Feature Set

For these checkoffs, we're adding two features to AquaTap: a motion detector
using the onboard IMU, and an idle mode to reduce power use. The code and analysis tools are in place. Fresh stationary and moving Saleae
recordings passed the timing and UART checks, and the phone reports slot 0
version 7.0.3 Active, Confirmed and Bootable. The original recordings, CSV
exports and reports are saved in [the 2026-11-16 run](docs/evidence/hapimatic/imu-checkoff-1-20261116/).
The screenshot-designated 10-second PPK2 result for 7.0.3 baseline and 7.0.4 low-power images implies a 26.80% mean-current reduction. The optimized CSV conflicts with that screenshot, so see [power evidence](docs/evidence/power/) for both preserved results and limitations. Idle/wake/reconnect/update demonstrations remain to be recorded.

We're using the **Seeed XIAO nRF52840 Sense** with its LSM6DS3TR-C IMU and
nRF Connect SDK v3.4.0. The build target is `xiao_ble/nrf52840/sense`, and the
current default firmware version is **7.0.3**. This demo needs the Sense
board; the regular XIAO nRF52840 doesn't have the onboard IMU.

| Checkoff | What the code does | What we still need to show |
| --- | --- | --- |
| 1: peripheral | Reads the IMU, detects motion, lights the green LED, and sends readings and timing signals to Saleae | Baseline 7.0.3 image reported Active/Confirmed/Bootable; fresh stationary and motion Saleae timing/UART checks passed |
| 2: low power | Slows BLE advertising and pauses the sample UART when idle; D3 shows when idle mode is active | A screenshot-designated 10 s result implies a 26.80% current reduction, but conflicts with the optimized CSV comparison; the 7.0.4 moving IMU threshold test still needs an active-mode repeat; idle entry, motion wake, phone reconnection and signed update evidence remain |

We've also added a [Hapimatic setup guide and task prompts](hapimatic/README.md).
The agent can use `tools/bench.py` to build and archive firmware, copy a
checked application UF2 to an identified board, record a real Saleae device,
and run the IMU and power checks. Each run gets its own files and action
journal. The power command analyzes PPK2 exports; a course adapter or the
operator still makes those measurements.

The public Hapimatic core needs Linux with systemd. Our Windows bench setup
script prepares the Python tools, while the Linux scripts install/start the
actual core. A class bridge is needed if those run on separate machines.
The Hapimatic session used for this run is recorded in the run metadata. The
raw captures are fresh live acquisitions from the real Saleae device; any
reused artifacts are explicitly labeled as imports in their evidence notes.

Run the commands below in PowerShell from the repository root. Use the
**existing signing key for your board**, stored privately outside Git. These
commands build the firmware and create the installation files. To flash it,
follow the [installation/update guide](aquatap_ble/fota/README.md) and save
the final Active/Confirmed image state.

**Measure the baseline first.** If you're doing both checkoffs, record power
use with version 7.0.2 before installing 7.0.3. The board's downgrade
protection can block the older version afterward. If the board already runs
7.0.3 or newer, use `-Version` to choose two higher versions, with the
optimized version above the baseline.

### Checkoff 1: IMU motion feature

The IMU is set to +/-4 g at 104 Hz, and the firmware reads acceleration every
20 ms. If any axis changes by at least 400 mg (0.4 g) between samples, the
green LED and motion output turn on for 250 ms. The code waits at least
500 ms between accepted events. The first reading sets the starting point,
so leaving the board still under gravity shouldn't trigger an alert. For
now, this is a simple motion demo for the bench.

```powershell
./aquatap_ble/fota/build.ps1 -Imu -Pristine -KeyDirectory ./aquatap_ble/keys
```

| XIAO pin | Saleae channel | Signal |
| --- | --- | --- |
| GND | Ground | Shared ground |
| D0 | CH0 | High while the firmware reads and converts a sample |
| D1 | CH1 | Motion output; follows the green LED |
| D2 | CH2 | High if there's a fault; low during normal operation |
| D6 / TX | CH3 | Sensor readings and configuration over UART, 115200 baud, 8N1 |

Record 10 seconds with the board sitting still, then another 10 seconds
while gently moving or tapping it. Save the original captures, decoded UART
readings and complete digital CSV exports in [IMU evidence](docs/evidence/imu/).
Check the exported data with:

```text
python tools/verify_imu_capture.py docs/evidence/imu/stationary.csv --expect-events none --report docs/evidence/imu/stationary.json
python tools/verify_imu_capture.py docs/evidence/imu/motion.csv --expect-events some --report docs/evidence/imu/motion.json
```

The script checks how often samples are read, how long each read takes, how
long the motion output stays on, and how quickly it responds. Save the UART
readings too, so we can compare the actual acceleration changes with the
motion output. The [IMU guide](docs/imu-checkoff-1.md) has the requirements,
a prompt to use in Hapimatic, and the full test procedure.

**Imported capture results (earlier run):** both recordings cover
10.061824 seconds at a configured 4 MS/s. The GPIO checks passed:

| Measurement | Stationary | Moving | Bench target |
| --- | --- | --- | --- |
| IMU read pulses | 503 | 503 | Enough samples to check timing |
| Median read interval | 20.01875 ms | 20.01875 ms | 18-22 ms |
| 95th-percentile interval | 20.04975 ms | 20.04950 ms | At most 30 ms |
| Longest read pulse | 0.47000 ms | 0.47025 ms | Under 10 ms |
| Motion output rises | 0 | 14 | None while stationary; events during motion |
| Complete motion pulse lengths | No pulses | 260.228-260.285 ms | 250-280 ms |
| Shortest gap between motion rises | No events | 500.465 ms | At least 500 ms, with 1 ms clock tolerance |
| Longest read-to-motion delay | No events | 0.009 ms | At most 2 ms |
| Fault signal | Stayed low | Stayed low | Low during normal operation |

The moving recording ends during the last motion pulse, so 13 complete
pulses were used for the duration measurement. We also decoded CH3 at
115200 baud, 8N1 with no framing errors. The stationary recording contains
502 complete sample reports and a partial final line; the moving recording
contains 503 complete sample reports. Both include five configuration
reports showing WHO_AM_I `0x6A`, CTRL1_XL `0x48` and CTRL2_G `0x02` (gyro ODR
off), with 20 ms sampling, a 400 mg threshold, a 250 ms hold and a 500 ms
cooldown. The decoded deltas,
trigger decisions and held outputs matched a replay of the motion policy.
All 14 accepted moving triggers were at or above 400 mg; the stationary
recording's largest reported change was 64 mg.

The [evidence notes](docs/evidence/imu/README.md) link these imported raw
recordings, timing reports, decoded UART and the script used to reproduce the
checks. They are retained as historical evidence and are not the fresh captures
from the 2026-11-16 checkoff run.

**Fresh 2026-11-16 captures:** Logic 2 automation identified real Saleae
`1CB7D7380A28544A`; both captures used channels 0-3 at 4 MS/s for 10 seconds.
Stationary analysis passed with 505 samples, median interval 20.01875 ms,
p95 20.01950 ms, maximum read pulse 0.4815 ms, no events, and maximum UART
delta 81 mg. Moving analysis passed with 504 samples, median interval
20.01875 ms, p95 20.01950 ms, maximum read pulse 0.4795 ms, and eight events.
The eight GPIO pulses lasted 260.241-260.366 ms; the minimum trigger spacing
was 580 ms. UART decoding found eight accepted triggers matching the eight
GPIO rises, no framing errors or replay errors, and triggering deltas from
426 to 1460 mg. Startup readback was WHO_AM_I `0x6A`, CTRL1_XL `0x48`, and
CTRL2_G `0x02`; reported settings were 20 ms, 400 mg, 250 ms and 500 ms. Both
GPIO and UART reports passed. The original `.sal` recordings, digital CSVs,
reports and decoded UART are in [the run evidence folder](docs/evidence/hapimatic/imu-checkoff-1-20261116/).
The operator reported phone slot 0 version 7.0.3 as Active, Confirmed and
Bootable. The existing signing key was preserved. The subsequent 7.0.4 low-power
build and 10-second PPK2 comparison are recorded in the Checkoff 2 section below.



**Repeat run on 2026-11-16:** the baseline code review found the committed IMU policy/configuration aligned with the target settings; no firmware source change was needed. The Windows run passed **81 Python tests** and **12 native motion-policy contracts**. A complete signed baseline build produced version **7.0.3+0** with 20 ms sampling, 400 mg threshold, 250 ms hold, 500 ms cooldown, and low-power disabled. Its key fingerprint `3ca7f11c3ec1e915` matches the existing 7.0.2 installer manifest, preserving the board's signing key. The DTC diagnostic pass remained enabled.

The run artifacts are in [the 2026-11-16 evidence folder](docs/evidence/hapimatic/imu-checkoff-1-20261116/), including the [build log](docs/evidence/hapimatic/imu-checkoff-1-20261116/build-20261116T072340.311789Z.log), [signed package manifest](docs/evidence/hapimatic/imu-checkoff-1-20261116/firmware-baseline/manifest.json), [action journal](docs/evidence/hapimatic/imu-checkoff-1-20261116/events.jsonl), and [preflight results](docs/evidence/hapimatic/imu-checkoff-1-20261116/preflight.json).

Windows execution initially failed inside the sandbox with `<3>WSL (2 - ) ERROR: UtilBindVsockAnyPort:317: socket failed 1` for `powershell.exe -NoProfile -Command "Get-Location"`; the same command succeeded when retried outside the sandbox, returning this repository path. NCS v3.4.0, west, nrfjprog, nrfutil, Logic 2, and the existing key were visible on Windows. The Saleae API package was installed, but the real-device probe failed because Logic 2 was not listening on **127.0.0.1:10430** (connection refused, WSA 10061). After the operator marked the bench ready, the runner repeated the probe and received the same refusal; it did not start a capture. A later probe after the operator reported the analyzer connected returned the same result. The analyzer connection in Logic 2 does not indicate that its separate Python automation server is enabled. The Ubuntu-side probe also lacked the Saleae package, and its test attempt could not write to the Windows-mounted checkout. The documented suite was rerun successfully in Windows instead.

**2026-11-16 physical checkoff:** the Windows bench runner reread `E:/INFO_UF2.TXT`, matched Board-ID `Seeed_XIAO_nRF52840_Sense`, verified the archived image hash and slot bounds, and copied only `02-aquatap-7.0.3-signed.uf2` (SHA-256 `885add329210ab98d10530fcd4f4583fedc74650e3d3d88cc88a3d18f23eb0ac`). The operator then reported phone slot 0 version 7.0.3 as Active, Confirmed and Bootable. The operator also saw “device does not support nRF Cloud OTA updates”; this baseline was built without `-Cloud`, so that message is expected and separate from its confirmed boot state. Earlier “handle is invalid” messages were not tied to an identified screen. Logic 2 automation on port 10430 exposed real Saleae device `1CB7D7380A28544A`. Fresh 10-second stationary and moving captures at 4 MS/s passed GPIO and UART analysis; the stationary run had zero events (max delta 81 mg), while motion produced eight accepted events (trigger deltas 426–1460 mg, minimum spacing 580 ms). At the close of the IMU run the baseline was still installed; the later low-power build, phone confirmation and PPK2 measurements are recorded below.


### Checkoff 2: idle mode and power comparison

When the board has been disconnected from the phone and hasn't detected
motion above the threshold for 30 seconds, it enters idle mode. It then
advertises over BLE about once a second and suspends the sample UART.
**D3/P0.29 goes high once both changes have succeeded.** Moving the board
enough to cross the motion threshold, or connecting a phone, brings it back
to normal mode.

The IMU still gets read every 20 ms in idle mode. The watchdog, pairing and
signed update path stay enabled. For this first version, the board stays in
normal mode while a phone is connected.

```powershell
# Recorded run: baseline 7.0.3 was measured before optimized 7.0.4.
./aquatap_ble/fota/build.ps1 -Imu -Version 7.0.3 -Pristine -KeyDirectory ./aquatap_ble/keys
./aquatap_ble/fota/build.ps1 -LowPower -Version 7.0.4 -Pristine -KeyDirectory ./aquatap_ble/keys
```

The installation files go into `aquatap_ble/build-fota-imu/install/` for
the baseline and `aquatap_ble/build-fota-imu-lowpower/install/` for idle
mode. Keep both manifests and image hashes so we know which builds were
measured. In the idle-mode manifest, check for `low_power_profile: true`,
a 30000 ms idle timeout and a 1000 ms advertising interval.

Set the PPK2 to Source Meter mode at **5.0 V**. Connect VOUT to the XIAO's
**5V** input and GND to GND. During measurement, disconnect the XIAO's USB,
battery and any other power source so all board current goes through the
PPK2. This setup measures the whole board at its 5 V input.

Leave the phone disconnected and the board still. Wait at least 40 seconds,
then record 70 seconds for each firmware version using the same instrument
settings. Save the original captures, CSV exports and screenshots in
[power evidence](docs/evidence/power/).

If the CSV headers are `Timestamp(ms)` and `Current(uA)`, use this command
to compare the same 60-second window from each recording:

```text
python tools/compare_power.py docs/evidence/power/baseline.csv docs/evidence/power/optimized.csv --voltage 5.0 --start-s 5 --duration-s 60 --report docs/evidence/power/comparison.json
```

If your export uses different headers or units, set the script's column and
unit options to match. The report gives average and peak current, charge,
energy and the percentage reduction. The average accounts for the time
between samples.

After measuring idle power, check that motion wakes the board, the IMU keeps
sampling, the phone can reconnect, and signed updates still work. The manual
doesn't specify a minimum percentage saving. The [power guide](docs/low-power-checkoff-2.md)
has the requirements, a Hapimatic prompt, and the full procedure.

**Recorded PPK2 result (2026-11-16):** the operator-provided 7.0.3 baseline and 7.0.4 low-power files use 100 kS/s. The 7.0.4 image was signed as version 7.0.4 with the existing board key (fingerprint `3ca7f11c3ec1e915`), flashed by application-only UF2 after PPK2 output was turned off and VOUT disconnected, and the operator reported slot 0 Active, Confirmed and Bootable. `compare_power.py` analyzed the requested 0-10 s CSV window at 5.0 V. Both CSVs match their native PPK2 sample data within export rounding.

| Metric (10 s window) | Baseline 7.0.3 (`low_power_profile=false`) | Optimized 7.0.4 (`low_power_profile=true`) |
| --- | ---: | ---: |
| Average current (uA) | 3373.040 | 2469 (screenshot charge / 10 s; display rounds to 2.47 mA) |
| Peak current (uA) | 16596.572 | 14950 (screenshot) |
| Charge (uAh) | 9.36956 | 6.85833 (screenshot) |
| Energy at 5.0 V (mWh) | 0.046848 | 0.034292 (screenshot) |
| Average-current reduction | Reference | 26.80% (screenshot ground truth) |

The operator designated the Power Profiler screenshot as ground truth for the optimized 10 s window. Its 2.47 mA mean, 14.95 mA peak and 24.69 mC charge imply 2.469 mA mean and 26.80% average-current reduction versus the baseline CSV. The supplied `lowpower.csv` and native file are internally consistent at 100 kS/s, but their requested 0-10 s window gives 3383.844 uA mean and a 0.32% increase; this conflict is preserved in [the CSV comparison report](docs/evidence/power/2026-11-16-optimized-7.0.4/power-comparison-10s.json), while the screenshot-based result is in [its own report](docs/evidence/power/2026-11-16-optimized-7.0.4/screenshot-ground-truth-comparison.json). The screenshot does not identify firmware, offset, voltage or sample rate. Native captures are 15.01695 s (baseline; CSV is a 10 s subset) and 18.44223 s (optimized), shorter than the documented 70 s procedure. See [all power evidence](docs/evidence/power/). Build/flash evidence and the Hapimatic-visible transcript excerpt are in [the power session folder](docs/evidence/hapimatic/power-checkoff-2-20261116/).


**7.0.4 low-power IMU validation attempt:** fresh 10-second Saleae recordings used the real analyzer at 4 MS/s. GPIO sample timing passed in both stationary and moving captures (median interval 20.019 ms; p95 20.0495 ms stationary and 20.01975 ms moving). The stationary UART had 142 complete sample records, a maximum delta of 12 mg, and one framing error; it did not provide a complete 10-second stream. The moving capture had no decoded UART bytes and no motion-output pulses. Therefore the 20 ms sampling requirement passes on GPIO, but changing moving acceleration readings and the >=400 mg motion trigger are **not verified** on this low-power image. UART suspension is consistent with idle mode; the run did not capture D3, and the device needs an active-mode repeat with the phone connected. Preserve this attempt in [the 7.0.4 Saleae evidence folder](docs/evidence/hapimatic/imu-lowpower-validation-20261116/).
### Tests and what is left to finish

| What we've checked locally | Result |
| --- | --- |
| Python checks for diagnostics, packaging, recording analysis and bench automation | 81 passed |
| C motion tests | 12 passed |
| C idle-mode tests | 8 passed |
| Baseline 7.0.2 and idle-mode 7.0.3 firmware, including MCUboot | Both built, signed and packaged with a temporary test key; signature, version, slot size and UF2 address checks passed |
| Hardware baseline 7.0.3 and low-power 7.0.4, existing board key | Both signed with fingerprint `3ca7f11c3ec1e915`; 7.0.4 manifest verified low-power settings, app UF2 flash completed, operator reported slot 0 Active/Confirmed/Bootable |
| Optional device-tree diagnostic | Still needs to run in a normal CI or bench build; the vendor's DTC tool failed locally |

Earlier compile-only builds skipped the optional DTC diagnostic in temporary
build folders; devicetree generation and Kconfig still ran. Those test-key
images were not flashed. The later signed 7.0.3/7.0.4 hardware builds used
the existing board key; the 7.0.4 flash and phone-reported image state are
recorded above.

To run the software tests:

```text
python tools/check.py
python tools/test_motion.py
python tools/test_power.py
```

The C tests need GCC or Clang. On the development Windows machine, add
`--cc C:/msys64/ucrt64/bin/gcc.exe` to each C test command. CI also builds
both firmware options; see the [development workflow](docs/closed-loop-development.md).

- [x] Add both firmware options and the analysis tools, and commit the code locally.
- [x] Save the Hapimatic visible user/assistant transcript excerpt and the build/flash/capture journals for this run: [session record](docs/evidence/hapimatic/power-checkoff-2-20261116/session-visible-transcript.json).
- [x] Save the Saleae recordings and CSVs, decode UART, and add the measured IMU results above.
- [x] Record the XIAO Sense board ID and operator-reported Active/Confirmed/Bootable 7.0.3 and 7.0.4 image states; collect PPK2 baseline/optimized files.
- [x] Record the screenshot-designated 10 s comparison (26.80% reduction implied); retain the conflicting CSV comparison and limitations.
- [ ] Repeat the 7.0.4 moving IMU test in active mode, then capture a longer matched PPK2 run and record idle entry, motion wake, phone reconnect and signed-update behavior.
- [x] Push the README and evidence to GitHub.
- [ ] Submit a PDF of the current GitHub README to Gradescope (3.7.1-3.7.2).

The BLE and fleet results below come from version 7.0.0 and earlier releases.
The IMU results above come from fresh recordings. The screenshot-based 10 s result is recorded as a 26.80% mean-current reduction per the operator’s ground-truth instruction, but it conflicts with the supplied optimized CSV (which shows a 0.32% increase); a longer matched capture/export is needed to resolve the evidence conflict. The 7.0.4 GPIO timing passed, but the moving UART and motion-output evidence did not; repeat in active mode with the phone connected.

## Development Timeline

![AquaTap development timeline](docs/images/development_timeline.png)

| Date   | Course milestone                 | AquaTap work                                                                            |
| ------ | -------------------------------- | --------------------------------------------------------------------------------------- |
| Sep 28 | Pitch #1                         | Concept, market, and competitive analysis                                               |
| Oct 12 | Wireless demo + secure FW update | BLE and acoustic link on the bench rig; secure OTA (DFU); beacon purchased and tested   |
| Oct 19 | CI pipeline + peripheral TDD     | Ultrasonic, IMU, and haptic driver unit tests running in CI                             |
| Nov 2  | Pitch #2                         | Refined concept with interview findings; pricing and BOM including the purchased beacon |
| Nov 9  | HIL testing + AI                 | HIL rig with simulated wall echo; waterproof enclosure and power                        |
| Nov 16 | Fleet management                 | OTA and telemetry for multi-unit pools                                                  |
| Nov 23 | Stakeholder meeting              | Interviews with swimmers, coaches, and pool operators complete                          |
| Dec 7  | Demo Day: MVP + pitch            | Wearable + purchased beacon working in pool trials                                      |
| Dec 12 | Final report (website)           | [Project website](https://ese5180.github.io/f26-t11-aquatap/) with the retrospective and demo video |

## 3.5 Wireless Demo & Secure Firmware Updates

### Development environment and demo scope

The wireless check-in uses the **Seeed XIAO nRF52840 Sense**, board target `xiao_ble/nrf52840/sense`, running **Zephyr through nRF Connect SDK v3.4.0**. The shared application is [aquatap_ble/](aquatap_ble/); its [FOTA profile](aquatap_ble/fota/README.md) adds MCUboot, custom signing, external-flash staging, and BLE updates to the same BLE application. The separate [firmware/](firmware/README.md) project targets the nRF52840 DK and is not the XIAO wireless demo.

This is a bench demonstration of the planned phone-to-wearable interface. The onboard red LED represents the haptic motor because the external sensor and motor were not yet available. Battery and heart-rate values are simulated. Underwater acoustic ranging, physical haptics, and pool operation have not been demonstrated by this check-in.

### Wireless demonstration

An iPhone connected to the XIAO using **nRF Connect for Mobile**. Writes of `01` and `00` to the Immediate Alert service / Alert Level characteristic (`1802` / `2A06`) turned the red LED on and off. These are single hexadecimal bytes sent with **Write Without Response**, not text strings. The firmware also maps `02` to LED on and clears the LED on disconnect; those additional behaviors should be checked during the live demonstration.

BLE reads returned simulated battery data. In **nRF Connect Device Manager**, an MCUmgr Simple Management Protocol (SMP) echo request returned `Hello!`, verifying the management connection used for firmware updates.

### 3.5.1 Bootloading and firmware security

The existing stock boot chain is preserved. MCUboot is installed at internal address `0x27000`, rather than replacing the stock UF2 loader or the existing S140/MBR region.

```mermaid
flowchart TD
    R["Reset"] --> S["Existing stock boot chain<br/>S140 / MBR + UF2 loader preserved"]
    S --> M["MCUboot at 0x27000<br/>signature check, downgrade prevention,<br/>watchdog fed during swaps"]
    M --> V["Validate signed application (slot 0, every boot)"]
    V --> A["Run AquaTap from internal slot 0 at 0x37000"]
    A --> H["Self-tests, watchdog supervision,<br/>trial image confirmed or reverted by the firmware"]
```

Firmware update flow:

```text
iPhone / nRF Connect Device Manager
  -> BLE / MCUmgr SMP over an encrypted (paired) link
  -> AquaTap admission hook: rejects a lower version at the first chunk (SEC-02) and any
     upload while the running image is still on trial (slot 1 is the rollback image)
  -> Signed image written to external QSPI slot 1, marked for test, reset requested
  -> MCUboot validates the image (signature, version >= running), swaps it into slot 0 via scratch
  -> New application boots on trial: self-tests, advertising, a phone connection and 30 s of
     supervised uptime -> it confirms itself; otherwise (or at 10 min) it reboots and MCUboot
     swaps the previous image back
```

The **application handles the download, admission and acceptance**; **MCUboot handles signature validation, downgrade prevention and the swap/revert at reboot**. BLE was selected because it already provides AquaTap's phone interface and supports both configuration and updates without additional gateway hardware. The planned underwater acoustic link is for wall detection, not firmware transfer. The full design, memory map, configuration options and hardware test procedure are in [aquatap_ble/fota/README.md](aquatap_ble/fota/README.md); the fleet variant (metrics, reboot reasons, flash-backed coredumps) in [aquatap_ble/fota/FLEET.md](aquatap_ble/fota/FLEET.md).

Images are signed with a project-specific **ECDSA P-256 key** per board (`aquatap_ble/keys/`, excluded from Git; the second XIAO has its own key directory). Updates must reuse the key trusted by the installed MCUboot; the build script refuses to generate a key for an update. The [build script](aquatap_ble/fota/build.ps1) and [packaging checks](aquatap_ble/fota/package.py) verify the signature, the header version against `aquatap_ble/VERSION`, the DIS firmware-revision string, the BLE transport settings, the installation address ranges and the security-relevant configuration (downgrade prevention, slot-0 validation, watchdog feed, encrypted SMP and alert characteristics, and for the fleet variant the coredump flash layout) before producing the demo files, and record SHA-256 digests in `manifest.json`.

Binary sizes from the container build of the current profile (`7.0.0`). Binary size and reserved partition capacity are different; the [partition overlay](aquatap_ble/fota/partitions.overlay) defines the allocations, which are the same for every build variant.

| Component                               |               Binary size | Storage allocation                                                            |
| --------------------------------------- | ------------------------: | ----------------------------------------------------------------------------- |
| MCUboot                                 |              38,032 bytes | Internal flash at `0x27000`, 64 KiB                                           |
| AquaTap 7.0.0 application (BLE / fleet) | 240,108 / 300,416 bytes | Internal slot 0 at `0x37000`, 660 KiB (minus the 2 KiB swap trailer)          |
| Signed 7.0.0 update (BLE / fleet)       | 240,260 / 300,568 bytes | External QSPI slot 1 at offset `0x00000`, 660 KiB                             |
| Memfault coredump (fleet variant)       | Not an application binary | Internal flash at `0xDC000`, 64 KiB, untouched by swaps                       |
| Swap scratch                            | Not an application binary | External QSPI at offset `0xB5000`, 4 KiB                                      |
| Health record                           |             64 bytes used | Retained SRAM at `0x2003FC00`, 1 KiB (excluded from both images)              |

### Firmware update results

Recorded with the previous profile (`AquaTap-OTA-v1` → `v2`, before the supervision work): the signed v2 image was uploaded over BLE with **nRF Connect Device Manager**. MCUboot swapped the images, and the phone confirmed the new firmware. After the update restart, Device Manager reported:

| Image slot | Version | Status                      |
| ---------- | ------- | --------------------------- |
| Slot 0     | 2.0.0   | Bootable, Confirmed, Active |
| Slot 1     | 1.0.0   | Bootable                    |

LED control also worked after the update. This records a successful update and application restart; persistence after a separate power cycle remains to be verified.

![nRF Connect Device Manager showing AquaTap-OTA-v2 with version 2.0.0 active and confirmed in slot 0 and version 1.0.0 in slot 1](image/README/1793579927713.png)

Cloud-delivered updates (3.0.0 → 4.0.0 → 5.0.0) and the first installation of the current flash layout (6.0.0, with a flash-stored coredump read back over USB) are recorded in [section 3.6](#36-fleet-management) and in [FLEET.md](aquatap_ble/fota/FLEET.md). The current profile (7.0.0) has been compile-verified for all variants and its decision logic is unit-tested (31 host tests in `aquatap_ble/tests/fw_policy`, 22 packaging tests in `aquatap_ble/fota/tests`), but its hardware test procedure ([fota/README.md §8](aquatap_ble/fota/README.md)) has not been run yet.

### Update failure handling and current limits

| Failure or concern                                       | Configured handling                                                                                                                                                                                                                                                                                                                                                                                                                 | Verification status                                                                                                     |
| -------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| Wrong signing key, invalid signature, or corrupted image | MCUboot image validation checks integrity and the ECDSA signature before booting the candidate; primary-slot validation runs on every boot. A rejected candidate is erased from slot 1.                                                                                                                                                                                                                                              | Rejection tests on the board remain unverified (T8, T9).                                                                |
| Faulty application with a valid signature                | Scratch-swap test mode retains the previous image. The new image must pass its self-tests, advertise, accept a connection and run 30 s under watchdog supervision before it confirms itself; a crash, watchdog reset, failed self-test or 10 min without meeting the criteria reverts it. Confirming a faulty image from the phone (Device Manager "Confirm" mode) removes this fallback, so use "Test" or "Test and Confirm". | Unconfirmed-image reversion remains unverified (T3, T4, T5).                                                            |
| Hung application or hung BLE controller                  | 10 s hardware watchdog, fed only while the main loop and a periodic HCI liveness probe of the controller both report in; the watchdog pre-timeout interrupt records which checkpoint starved. MCUboot feeds the watchdog during swaps.                                                                                                                                                                                                | Unverified (T5).                                                                                                        |
| Crash loop of a confirmed image                          | Consecutive abnormal resets are counted in retained RAM (Memfault's reboot record is consulted too, so the fleet `CRASH` assertion counts); at 3 the firmware starts in safe mode (BLE + SMP + alert only, `AquaTap-v<ver>-SAFE`) so a fix can be installed; 10 min healthy or a power cycle clears the count.                                                                                                                      | Unverified (T14, T16).                                                                                                  |
| Interrupted BLE download                                 | The application stages the download in external slot 1 before requesting an update, leaving the running application in internal slot 0; a new upload restarts (or resumes by hash).                                                                                                                                                                                                                                                 | Interrupted-transfer recovery remains unverified (T10).                                                                 |
| Unauthorized update access                               | SMP, the alert level and the fleet diagnostic characteristic are only reachable over an encrypted LE Secure Connections link (Just Works pairing by default, fixed-passkey authenticated pairing optional).                                                                                                                                                                                                                          | Unverified on the phone (T12). SEC-03 is implemented as "encrypted"; "authenticated" needs the passkey variant.          |
| Downgrade                                                | Bootloader (`CONFIG_MCUBOOT_DOWNGRADE_PREVENTION`) and application (upload hook) both refuse an image with a lower `major.minor.revision`; reverting an unconfirmed image is not a downgrade and stays possible.                                                                                                                                                                                                                       | Unverified (T6, T7).                                                                                                    |
| Flash layout change                                      | Boards installed before 6.0.0 have 724 KiB slots; the swap trailer moves with the slot end, so they must take MCUboot and application together over USB (`00-aquatap-<ver>-usb-install.uf2`). The combined installer is produced for every build.                                                                                                                                                                                  | Procedure documented; the original XIAO (`76048F1047FD964C`, 5.0.0) still has to be migrated.                           |

The preserved USB UF2 loader provides a physical recovery path that can replace MCUboot; this demonstration does not establish an immutable hardware root of trust. Signed UART recovery, the manual's extra-credit feature, is not implemented. Whether the stock loader clears the reset-reason register is unknown; the design captures the register before Memfault clears it and classifies resets from its own breadcrumbs first, so it does not depend on it (T15).

### Reproduce the BLE and FOTA demonstration

1. Install **nRF Connect SDK v3.4.0** and its matching toolchain, and pull this repository. Each team member must independently build and flash the shared project; per-member confirmation has not yet been recorded here.
2. Obtain the signing key of the target board as `aquatap_ble/keys/aquatap-signing.pem` (original XIAO) or `aquatap_ble/keys/new-xiao-B3E0490E1C63B4D0/aquatap-signing.pem` (second XIAO); never commit it. From the repository root in PowerShell:

   ```powershell
   ./aquatap_ble/fota/build.ps1                                   # BLE variant for the version in aquatap_ble/VERSION
   ./aquatap_ble/fota/build.ps1 -Fleet -KeyDirectory ./aquatap_ble/keys/new-xiao-B3E0490E1C63B4D0
   ./aquatap_ble/fota/build.ps1 -Version 6.9.0                    # lower-version image for the downgrade-rejection test
   ```

   Packaging fails if the signature, header version, DIS string, UF2 address ranges or the security configuration are wrong; outputs land in `aquatap_ble/build-<variant>/install/` with a `manifest.json`.
3. Follow the [FOTA installation instructions](aquatap_ble/fota/README.md) to install `00-aquatap-<ver>-usb-install.uf2` (MCUboot and application) through the stock USB UF2 loader, and open the USB serial console to capture the boot log (self-test result, image state, acceptance decisions).
4. Connect to `AquaTap-v<ver>` in nRF Connect for Mobile. Write `01`, then `00`, to `1802` / `2A06`; accept the pairing prompt that the first write triggers; observe the LED. Read Device Information → Firmware Revision. Disconnect that app before connecting with Device Manager.
5. In Device Manager, read the image state and the bootloader info (`no-downgrade: true`), and verify the SMP echo response.
6. Bump `PATCHLEVEL` in `aquatap_ble/VERSION`, rebuild, transfer `aquatap-<ver>.signed.bin` to the phone and run the update in **Test** mode (to see the firmware confirm itself after 30 s) or **Test and Confirm**. Keep the board powered through upload, reset, reconnect, and confirmation.
7. Read the image state again and verify slot 0 is the new version, **Bootable, Confirmed, Active**. Recheck LED control. Then run the remaining tests of [fota/README.md §8](aquatap_ble/fota/README.md): power cycle, automatic revert, crash revert, downgrade rejection (application and bootloader), wrong-key and corrupted-image rejection, interrupted transfer, pairing enforcement, trial lock-out, safe mode, fleet crash classification.

### 3.5.2 Teaching Team Checkoff (manual Section 3.5.6)

Completed items below refer to the recorded bench sessions, not teaching-team signoff.

- [X] Demonstrate phone-to-XIAO BLE communication and alert LED control in the Zephyr project.
- [X] Demonstrate a signed BLE firmware update with MCUboot and external-flash staging; record v2 active and confirmed, with v1 retained in slot 1.
- [X] Verify LED control after the update restart.
- [X] Implement bootloader- and application-side downgrade prevention (SEC-02), encrypted-link SMP and alert access (SEC-03), watchdog supervision, reset-cause record with restart limit and safe mode, and firmware-side trial acceptance with automatic revert; one flash layout for all variants; compile-verified for all build variants, decision logic unit-tested.
- [ ] Run the hardware acceptance tests T1–T16 of `aquatap_ble/fota/README.md` on both XIAOs and record the serial logs and Device Manager evidence (power cycle, unconfirmed-image rollback, crash rollback, wrong-key/corrupted-image rejection, downgrade rejection, interrupted-transfer recovery, pairing enforcement, safe mode, fleet crash classification); migrate the original XIAO to the current layout with the combined USB installer first.
- [ ] Confirm every team member can pull, build, and flash the same shared project.
- [ ] Submit the current documentation to Gradescope and ensure the corresponding code and README are on GitHub before requesting checkoff.
- [ ] Demonstrate the wireless features and FOTA to a teaching-team member and explain the implementation, memory map, signing, and failure handling.

## 3.6 Fleet Management

### OTA Management with Version Information

AquaTap used Memfault/nRF Cloud to distribute signed firmware through an iPhone running nRF Connect Device Manager. Release **7.0.0** was uploaded and activated for the **default** cohort. The phone downloaded the update from the cloud and transferred it to the XIAO over BLE. After the update, Device Manager showed **7.0.0 — Bootable, Confirmed, Active**, with **6.0.0** retained in the secondary slot. LED control also worked after the update.

Release **6.0.0** was subsequently activated, and the cloud device list showed both XIAOs reporting **7.0.0** with hardware version `aquatap-xiao-sense`. Each board appeared under its own device ID.

![1794250196826](image/README/1794250196826.png)


### Metrics

XIAO **76048F1047FD964C**, running **5.0.0**, sent metrics to Memfault/nRF Cloud through nRF Connect Device Manager over BLE. The cloud timeline verified the following:

| Requirement                  | Demonstrated result                                                                                                                  |
| ---------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| Power status                 | `usb_power_present = 1` confirmed USB power was present. This is power status, not battery state of charge.                        |
| Zephyr default metrics       | `cpu_usage_pct` appeared in the cloud timeline, showing CPU usage telemetry.                                                       |
| Product-specific information | `alert_count_since_boot = 1` recorded one LED alert activation. `alert_active = 0` showed the alert was off after disconnecting. |

The alert metrics describe the onboard LED used to represent the haptic output; they do not represent measured obstacle distance or physical motor operation.

![1794237562560](image/README/1794237562560.png)

![1794237573404](image/README/1794237573404.png)

![1794237580418](image/README/1794237580418.png)

## 3.11 MVP Demo

The product direction is now the self-contained pod from the pitch deck: an
underwater pulse-echo sonar on the goggle strap measures the distance to the
wall itself, so no wall beacon is needed (this supersedes the beacon
description in *Product Function* above; see
[docs/pitch-implementation.md](docs/pitch-implementation.md)).

**Firmware 7.3.0** (`aquatap_ble`, `build.ps1 -Swim -Fleet`) combines:

- **Wall alerts on the pod** (work without any connection): SEN0599 sonar on
  UART0 at 20 Hz with checksum validation, median filtering, stale-data fault
  and baud fallback; four graded DRV2605L haptic stages (none / slow / fast /
  continuous) and a distinct sensor-fault pattern; configurable distances.
- **Lap log**: lengths, wall times and turn times, 200-entry log, paged BLE sync.
- **Six-axis IMU** (onboard LSM6DS3TR-C, 50 Hz) with *prototype* stroke/turn
  candidates — not validated swim metrics; calibration is deferred.
- **Encrypted BLE swim service** used by the browser dashboard
  ([tools/dashboard](tools/dashboard/README.md): live status, alert-zone editor,
  cue previews, lap sync; `41717561-5461-7000-8000-000000000001`; unchanged wire format 1).
- **Signed OTA**: MCUboot, ECDSA-P256 signatures, QSPI staging, trial images that
  confirm themselves only after self-tests and a BLE connection, rollback,
  downgrade prevention, watchdog-supervised threads, safe mode.
- **Memfault fleet telemetry**: product metrics (wall distance with explicit
  "unavailable", echo/sonar/haptic/IMU health, alert stage, commanded motor %,
  lengths, session time, IMU counters, prototype candidates), USB power status,
  default Zephyr metrics, reboot reasons and flash coredumps
  ([docs/mvp/TELEMETRY.md](docs/mvp/TELEMETRY.md)).

### Waterproof pod

The pod is a sealed, fully 3D-printed housing for the SEN0599 sonar and a
50 × 40 × 32 mm electronics block that includes the Adafruit #1407
wireless-charging receiver. It is modelled in CadQuery. The model, print files,
drawings and checks are in
[hardware/test_enclosure_refined](hardware/test_enclosure_refined/README.md),
which refines Reider's pod in [hardware/test_enclosure](hardware/test_enclosure/README.md).

<table>
  <tr>
    <td><img src="hardware/test_enclosure_refined/out/render_pod.png" alt="AquaTap pod on the goggle-strap base" height="300"></td>
    <td><img src="hardware/test_enclosure_refined/out/render_chest.png" alt="AquaTap pod on the chest-strap base" height="300"></td>
  </tr>
  <tr>
    <td align="center">Goggle strap: pivots ±40° in 10° clicks</td>
    <td align="center">Chest strap: sonar tilted 10° toward the pool floor</td>
  </tr>
</table>

- **Size:** 47 × 40 × 92 mm (110 mm with the sensor) and 52 mm off the head.
  The frontal area is about 1860 mm², 44 % less than Reider's pod.
- **Shape:** the nose blends into the body without a step, and a tapered tail
  fairing shrinks the wake to 59 % of the cross-section.
- **Sealing:** the nose cap is a plug with a TPU lip gasket and four snap tabs.
  The sonar passes through a 6 mm bulkhead, sealed by a TPU washer and an inner
  nut.
- **No openings for charging or the status light:** the receiver coil sits
  behind 1.5 mm of wall on the outer face, and a 3 mm LED shines through 0.8 mm
  of natural PETG in the nose.
- **Mounting:** one pivot puck clicks into either a goggle-strap base (22 × 5 mm
  strap tunnel) or a chest-strap base for elastic straps up to 35 mm wide.
- **Parts:** body, nose cap, puck and bases in PETG; plug gasket and sensor
  washer in TPU. Print-oriented STLs, STEP assemblies and
  [dimensioned drawings](hardware/test_enclosure_refined/out/dimensioned_views.png)
  are in `out/`.
- **Checked in CAD only:** `verify.py` checks electronics fit and installation,
  the sensor interface, pivot travel, cap removal, strap clearance, wall
  thickness and print overhangs, and all checks pass
  ([report](hardware/test_enclosure_refined/out/verification.md)). Nothing has
  been printed or tested in water yet.
- **Open items:** the printed parts weigh about 74 g at 100 % infill, above the
  40 g HRS-01 target (the pod floats with about 87 g of lift before the
  electronics go in). There is no switch, so standby has to be a BLE command,
  which firmware 7.3.0 does not have yet.

### Status

| Item | Built | Automatically tested | Verified on hardware | Verified in cloud |
| --- | --- | --- | --- | --- |
| Waterproof pod (3D-printed) | CAD, STEP and print-ready STL | yes (`verify.py`: fit, clearances, pivot, cap, walls, overhangs) | pending: not printed yet | — |
| Sonar → wall stage → haptic cue | yes | yes (23 policy tests) | yes on 7.2.0 (team); 7.3.0 pending | — |
| Lap log, settings, BLE sync with dashboard | yes | yes (wire-format + dashboard contract tests) | yes on 7.2.0 (team); 7.3.0 pending | — |
| Six-axis IMU, prototype candidates | yes | yes (9 motion tests, synthetic signals) | live data yes on 7.2.0 (team); pool calibration deferred | — |
| Product metrics in Memfault | yes | yes (7 telemetry tests) | pending | **pending: project key not supplied (placeholder build)** |
| Signed OTA 7.2.0 → 7.3.0 | yes (package-validated) | yes (release/key/version/size checks) | pending | pending (needs key) |
| Reboot reasons, decoded coredump | yes | — | yes for fleet v6 (FLEET.md); 7.3.0 pending | yes for v6; 7.3.0 pending |
| Two devices (manual §3.11.1) | — | — | **outstanding: one board set up** | — |

Release record, hashes and install steps: [docs/mvp/RELEASE.md](docs/mvp/RELEASE.md).
Demo script and the evidence to keep: [docs/mvp/DEMO-RUNBOOK.md](docs/mvp/DEMO-RUNBOOK.md).
Known-working baseline (7.2.0) and recovery files: [docs/mvp/BASELINE.md](docs/mvp/BASELINE.md).
Requirement-by-requirement firmware audit (manual + team SEC/HRS/SRS): [docs/mvp/REQUIREMENTS-AUDIT.md](docs/mvp/REQUIREMENTS-AUDIT.md).

### Build and test

```powershell
# Installable release for board B3E0490E1C63B4D0 (MCUboot trusts key 3ca7f11c3ec1e915).
# Fleet builds must live outside %USERPROFILE% (see RELEASE.md).
./aquatap_ble/fota/build.ps1 -Swim -Fleet -KeyDirectory <board key dir> `
    -ExpectKeyFingerprint 3ca7f11c3ec1e915 -Release -BuildDirectory C:\ncs\tmp\aq-fleet-swim
python tools/check.py                         # Python diagnostics + packaging tests
python tools/test_swim.py                     # and test_swim_motion / test_swim_packets /
python tools/test_swim_telemetry.py           #     test_motion / test_power (native gcc)
python tools/test_dashboard_contract.py       # firmware bytes decoded by the dashboard, plus its unit tests
node tools/dashboard/server.mjs --open        # AquaTap Live dashboard (tools/dashboard/README.md)
```

Without the Memfault project key, add `-AllowPlaceholderCloudKey`: the image
works but **cannot demonstrate live cloud data**.

## 3.13 Final Report

Our final report is on the project website: **https://ese5180.github.io/f26-t11-aquatap/**

- [Demo video](https://ese5180.github.io/f26-t11-aquatap/#demo-video) (under 5 minutes)
- [What went well](https://ese5180.github.io/f26-t11-aquatap/#successes), [what didn't](https://ese5180.github.io/f26-t11-aquatap/#challenges), [what we would do differently](https://ese5180.github.io/f26-t11-aquatap/#approach) and [design changes](https://ese5180.github.io/f26-t11-aquatap/#design-changes)
- [Hardware photos and CAD](https://ese5180.github.io/f26-t11-aquatap/#media)
- [Source code](https://ese5180.github.io/f26-t11-aquatap/#source) and [AI disclosure](https://ese5180.github.io/f26-t11-aquatap/#ai)

The website source is in [website/](website/).
