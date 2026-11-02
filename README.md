# ESE5180: IoT Venture

**Team Number:** 1337

**Team Name:** AquaTap

| Team Member Name    | Email Address                  |
| ------------------- | ------------------------------ |
| Reider McFeely      | reiderm@engineering.upenn.edu  |
| Dimitris Deliakidis | ddelias@engineering.upenn.edu  |
| Aktilek Skakova     | skakova@engineering.upenn.edu  |
| Talal Ammache       | tammache@engineering.upenn.edu |

**GitHub Repository URL:** https://github.com/ese5180/IoT_Venture_Project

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

## 3.5.6 Teaching Team Checkoff

BLE communication and signed firmware updates on the **Seeed XIAO nRF52840 Sense**, running **Zephyr through nRF Connect SDK v3.4.0**. The implementation is in [aquatap_ble/](aquatap_ble/).

### Wireless demonstration

An iPhone connected to the XIAO using nRF Connect for Mobile. Writes of `01` and `00` to the Immediate Alert characteristic (`1802` / `2A06`) turned the onboard red LED on and off. The LED represented the haptic motor because the sensor and motor were not yet available. BLE reads returned simulated battery data, and an SMP echo request returned `Hello!`.

### Boot process and firmware updates

```text
Reset -> Existing UF2 loader -> MCUboot -> Signature check -> AquaTap

Phone -> BLE/SMP -> Application downloads image to external flash
      -> Reset -> MCUboot validates and swaps images -> New firmware
      -> Phone confirms the running image
```

MCUboot was installed through USB while preserving the existing UF2 loader. Firmware was signed with a project-specific **ECDSA P-256 key**; the private key was excluded from Git. BLE was selected because it already provides the product's phone interface. The running application handled the download; MCUboot handled signature verification and image swapping at reboot.

| Component                              |   Binary size | Storage allocation                                |
| -------------------------------------- | ------------: | ------------------------------------------------- |
| MCUboot                                |  37,864 bytes | Internal flash,`0x27000`, 64 KiB                |
| AquaTap v2 application, before signing | 230,924 bytes | Internal slot 0,`0x37000`, 724 KiB              |
| Signed v2 update                       | 231,074 bytes | External QSPI slot 1, offset `0x00000`, 724 KiB |
| Swap scratch                           |            — | External QSPI, offset `0xB5000`, 4 KiB          |

The signed v2 image was uploaded with nRF Connect Device Manager. MCUboot swapped the images, and the phone confirmed the new firmware. After the restart check, the device reported:

| Image slot | Version | Status                      |
| ---------- | ------- | --------------------------- |
| Slot 0     | 2.0.0   | Bootable, Confirmed, Active |
| Slot 1     | 1.0.0   | Bootable                    |

LED control also worked after the update.

![1793579927713](image/README/1793579927713.png)
