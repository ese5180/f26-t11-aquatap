# ESE5180: IoT Venture

**Team Number:** 1337

**Team Name:** AquaTap

| Team Member Name    | Email Address                  |
| ------------------- | ------------------------------ |
| Reider McFeely      | reiderm@engineering.upenn.edu  |
| Dimitris Deliakidis | ddelias@engineering.upenn.edu  |
| Aktilek Skakova     | skakova@engineering.upenn.edu  |
| Talal Ammache       | tammache@engineering.upenn.edu |

**GitHub Repository URL:** https://github.com/ese5180/f26-t11-aquatap

## Concept Development

### Product Function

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

### Target Market & Demographics

**Beachhead:** adaptive swim programs and university rec centers, for training and lap swim (not competition). Competition rules still require tappers for the most visually impaired classes; daily training is where the tapper bottleneck hurts most.

| Segment        | Who                                   | Notes                                                                                      |
| -------------- | ------------------------------------- | ------------------------------------------------------------------------------------------ |
| Primary user   | Blind and low-vision swimmers         | Recreational, fitness, and training athletes who want to swim laps without a tapper        |
| Secondary user | Adaptive swim coaches and instructors | Configure alerts through a BLE app; freed from tapping to actually coach                   |
| Buyer          | Organizations and individuals         | Adaptive sports programs, swim clubs, rec centers, rehab facilities; swimmers and families |

**Market sizing** (pricing assumption: $199 kit = wearable + purchased wall beacon; BOM ≈ $70–100 at prototype volumes, to be re-costed with the beacon's purchase price):

|            | Value                                                                                                     | Basis |
| ---------- | --------------------------------------------------------------------------------------------------------- | ----- |
| TAM        | $215M | 1.08M blind Americans [1] × $199 (broad one-time ceiling)                                        |       |
| SAM        | $10.7M | Assume 5% swim regularly or through a program → 54,000 kits × $199 (to validate in interviews) |       |
| Year-1 SOM | $60K | 300 kits (~30 organizations × 10 kits) × $199 (planning goal, not a forecast)                    |       |

[1] NORC / JAMA Ophthalmology, US prevalence of visual acuity loss and blindness (2017 est.): 7.08M with vision loss, 1.08M blind.

**Competitive landscape:**

| Option               | How it works                                          | Automatic?    | Gap                                                              |
| -------------------- | ----------------------------------------------------- | ------------- | ---------------------------------------------------------------- |
| Human tapper         | Coach taps swimmer with a foam pole                   | No            | Needs a trained person every session; bad timing → injury or DQ |
| Samsung Blind Cap    | Coach presses app button → cap vibrates              | No            | Still coach-triggered; never sold commercially                   |
| Optic (Loughborough) | Wall unit + goggle wearable, bone-conduction audio    | Yes           | Student concept, not on market                                   |
| HydroSight           | Ultrasonic sensing, audio cue                         | Yes           | Licensing stage; audio only                                      |
| **AquaTap**    | Purchased wall beacon + wearable, graded haptic alert | **Yes** | **Silent, automatic, swimmer trains solo**                 |

### Stakeholders

Stakeholders to interview (Oct 5 – Nov 23, ahead of the Nov 23 stakeholder meeting deliverable):

- Blind and low-vision swimmers
- Adaptive swim coaches
- Swim instructors
- Pool operators (mounting the beacon, managing a fleet of wearables)

### System-Level Diagrams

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

### Security Requirements Specification

Draft targets, to be refined as the course security labs progress.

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
| Dec 12 | Final report (website)           |                                                                                         |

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
    S --> M["MCUboot at 0x27000"]
    M --> V["Validate signed application"]
    V --> A["Run AquaTap from internal slot 0 at 0x37000"]
```

Firmware update flow:

```text
iPhone / nRF Connect Device Manager
  -> BLE / MCUmgr SMP
  -> Running AquaTap application writes signed image to external QSPI slot 1
  -> Mark image for test and reset
  -> MCUboot validates image and swaps it into internal slot 0 using scratch
  -> New application boots; phone reconnects and confirms the running image
```

The **application handles the image download**; **MCUboot handles signature validation and image swapping at reboot**. BLE was selected because it already provides AquaTap's phone interface and supports both configuration and updates without additional gateway hardware. The planned underwater acoustic link is for wall detection, not firmware transfer.

Images are signed with a project-specific **ECDSA P-256 key**. The private key, `aquatap_ble/keys/aquatap-signing.pem`, is excluded from Git. Updates must reuse the key trusted by the installed MCUboot. The [build script](aquatap_ble/fota/build.ps1) and [packaging checks](aquatap_ble/fota/package.py) verify the application signature, version, BLE transport settings, and installation address ranges before producing the demo files.

The following binary sizes are from the recorded v2 demo build. Binary size and reserved partition capacity are different; the [partition overlay](aquatap_ble/fota/partitions.overlay) defines the allocations.

| Component                              |      Recorded binary size | Storage allocation                                  |
| -------------------------------------- | ------------------------: | --------------------------------------------------- |
| MCUboot                                |              37,864 bytes | Internal flash at `0x27000`, 64 KiB               |
| AquaTap v2 application, before signing |             230,924 bytes | Internal slot 0 at `0x37000`, 724 KiB             |
| Signed v2 update                       |             231,074 bytes | External QSPI slot 1 at offset `0x00000`, 724 KiB |
| Swap scratch                           | Not an application binary | External QSPI at offset `0xB5000`, 4 KiB          |

### Firmware update results

The signed v2 image was uploaded over BLE with **nRF Connect Device Manager**. MCUboot swapped the images, and the phone confirmed the new firmware. After the update restart, Device Manager reported:

| Image slot | Version | Status                      |
| ---------- | ------- | --------------------------- |
| Slot 0     | 2.0.0   | Bootable, Confirmed, Active |
| Slot 1     | 1.0.0   | Bootable                    |

LED control also worked after the update. This records a successful update and application restart; persistence after a separate power cycle remains to be verified.

![nRF Connect Device Manager showing AquaTap-OTA-v2 with version 2.0.0 active and confirmed in slot 0 and version 1.0.0 in slot 1](image/README/1793579927713.png)

### Update failure handling and current limits

| Failure or concern                                       | Configured handling                                                                                                                                                    | Verification status                                                                                                                                                                        |
| -------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Wrong signing key, invalid signature, or corrupted image | MCUboot image validation checks integrity and the ECDSA signature before booting the candidate; primary-slot validation is also enabled.                               | Rejection tests on the board remain unverified.                                                                                                                                            |
| Faulty application with a valid signature                | Scratch-swap test mode retains the previous image. A test image left unconfirmed is intended to revert on the next reset.                                              | Unconfirmed-image reversion remains unverified. There is no configured watchdog, so a hung application requires a manual reset. Confirming a faulty image removes this test-mode fallback. |
| Interrupted BLE download                                 | The application stages the download in external slot 1 before requesting an update, leaving the running application in internal slot 0.                                | Interrupted-transfer recovery remains unverified.                                                                                                                                          |
| Unauthorized update access or downgrade                  | The demo permits SMP access without BLE pairing. Signing authenticates the image, but pairing and version-based downgrade prevention are not established by this demo. | SEC-02 and SEC-03 remain product requirements, not completed check-in results.                                                                                                             |

The preserved USB UF2 loader provides a physical recovery path that can replace MCUboot; this demonstration does not establish an immutable hardware root of trust. Signed UART recovery, the manual's extra-credit feature, is not implemented.

### Reproduce the BLE and FOTA demonstration

1. Install **nRF Connect SDK v3.4.0** and its matching toolchain, and pull this repository. Each team member must independently build and flash the shared project; per-member confirmation has not yet been recorded here.
2. From the repository root, build the signed v1 installation and v2 update. The script defaults to `C:\ncs\v3.4.0` and toolchain `C:\ncs\toolchains\dcbdc366a1`; use its `-Sdk` and `-Toolchain` arguments if the local paths differ.

   ```powershell
   Set-Location aquatap_ble
   ./fota/build.ps1 -Version 1
   ./fota/build.ps1 -Version 2
   ```

   Before rebuilding an update for an already provisioned board, restore the team's existing signing key privately. Do not generate a replacement key for that board. Build outputs and private keys are not committed to the repository.
3. Follow the [FOTA installation instructions](aquatap_ble/fota/README.md) to install `build-fota/install/01-mcuboot.uf2`, then `build-fota/install/02-aquatap-v1-mtu247-signed.uf2`, through the stock USB UF2 loader. This initial installation uses USB; the subsequent v1-to-v2 firmware transfer uses BLE. Do not substitute the ordinary unsigned BLE demo UF2 for the signed installation image.
4. Connect to `AquaTap-OTA-v1` in nRF Connect for Mobile. Write `01`, then `00`, to `1802` / `2A06` and observe the LED; read the simulated battery value. Disconnect that app before connecting with Device Manager.
5. In Device Manager, read the image state and confirm v1 if it is unconfirmed. Verify the SMP echo response. If scanning hides the device, disable the advertised-SMP-service filter; the application exposes SMP without advertising its UUID.
6. Transfer `build-fota/install/aquatap-v2-mtu247.signed.bin` to the phone and select it for the BLE firmware upgrade. Use test-and-confirm when offered. Keep the board powered through upload, reset, reconnect, and confirmation. The profile requests ATT MTU 247 and 251-byte ACL buffers; an older build with a 62-byte write payload was rejected by the iPhone updater before transfer.
7. Read image state again and verify slot 0 is `2.0.0`, **Bootable, Confirmed, Active**. Recheck LED control. Power-cycle separately and repeat those checks, recording that result. Use a separate unconfirmed test update for the rollback test rather than treating a confirmed update as rollback evidence.

### 3.5.2 Teaching Team Checkoff (manual Section 3.5.6)

Completed items below refer to the recorded bench session, not teaching-team signoff.

- [X] Demonstrate phone-to-XIAO BLE communication and alert LED control in the Zephyr project.
- [X] Demonstrate a signed BLE firmware update with MCUboot and external-flash staging; record v2 active and confirmed, with v1 retained in slot 1.
- [X] Verify LED control after the update restart.
- [ ] Verify a separate power cycle, unconfirmed-image rollback, wrong-key/corrupted-image rejection, and interrupted-transfer recovery.
- [ ] Confirm every team member can pull, build, and flash the same shared project.
- [ ] Submit the current documentation to Gradescope and ensure the corresponding code and README are on GitHub before requesting checkoff.
- [ ] Demonstrate the wireless features and FOTA to a teaching-team member and explain the implementation, memory map, signing, and failure handling.

## 3.6 Fleet Management

### OTA Management with Version Information

AquaTap used Memfault/nRF Cloud to distribute signed firmware through an iPhone running nRF Connect Device Manager. Release **4.0.0** was uploaded and activated for the **default** cohort. The phone downloaded the update from the cloud and transferred it to the XIAO over BLE. After the update, Device Manager showed **4.0.0 — Bootable, Confirmed, Active**, with **3.0.0** retained in the secondary slot. LED control also worked after the update.

Release **5.0.0** was subsequently activated, and the cloud device list showed both XIAOs reporting **5.0.0** with hardware version `aquatap-xiao-sense`. Each board appeared under its own device ID.

![1794237694030](image/README/1794237694030.png)

![1794237869350](image/README/1794237869350.png)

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
