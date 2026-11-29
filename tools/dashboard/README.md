# AquaTap Live: the browser dashboard

AquaTap Live connects to the AquaTap pod over Web Bluetooth after a swim (radio does not reach
through water). Use it to watch the sonar live, set where the pod buzzes, play the cues, sync the
lap log and export data. It talks to the encrypted swim service of firmware 7.2.0 and later (wire
format 1, unchanged in 7.3.0). It needs no build step and has no dependencies, and nothing is sent
to a server.

## Start it

Web Bluetooth works only in Chrome or Edge on a computer, from `https://` or `http://127.0.0.1`.

- **Windows:** double-click `tools/dashboard/Start-AquaTap.cmd`. It starts a local server and
  opens Edge or Chrome at <http://127.0.0.1:8788>. Keep the window open, and press Ctrl+C to stop.
- **Any OS with Node.js 18+:** `node tools/dashboard/server.mjs --open` (add `--port 8790` if
  8788 is taken). The server listens on this computer only.

Then click **Connect AquaTap**, pick the pod, and accept the pairing prompt. Every swim
characteristic needs a paired, encrypted link. The pod accepts one connection at a time, so close
nRF Connect or Device Manager first.

To explore without a pod, click **Try the demo** (or open `?demo=1`). Demo mode is labelled on
every screen. It never uses Bluetooth, and demo sessions can't be saved as real swims.

## Views

| View | What it shows and does |
| --- | --- |
| **Live** | Wall distance, wall state and the cue being played, the motor command (%) and sonar state, all on a zone diagram with a live marker. Also lengths, distance swum and session time with average pace, the six-axis motion chart with prototype stroke and turn candidates, cue previews and device health. |
| **Alert zones** | The zone editor (see below), plus a live check that shows which cue the current reading triggers. With unsaved changes it also shows the cue those distances would trigger. |
| **Session** | Sync the lap log (up to 200 entries, read in pages of 80), with splits and wall-departure times per length, the fastest length and average pace. Start a **New session** (resets the pod's lap log, timer and motion counters after saving a snapshot), save snapshots in this browser, and set the pool length used for distance and pace. |
| **Device** | Name, firmware (Device Information), connection, health (sonar, haptic driver, IMU, lap log), IMU sample and error counters, the activity log, a packet inspector and the colour theme (system, light or dark). |

The header always shows the connection state. On the views other than Live it also shows the
current distance and cue. On phones the views move to a bottom tab bar.

## Alert zones: where the pod buzzes

As the wall gets closer, the pod steps through four stages:

| Stage on the pod | Starts at | Cue | Pool preset | Bucket preset |
| --- | --- | --- | --- | --- |
| Wall in range | slow-pulse distance (`range`) | 150 ms every 1 s at 60 % | 3.00 m | 0.60 m |
| Close to wall | faster-pulse distance (`close`) | 150 ms every 350 ms at 80 % | 2.00 m | 0.40 m |
| Turn cue | turn-now distance (`turn`) | continuous at 100 %, up to 3 s | 1.20 m | 0.20 m |
| (all) | **hysteresis** | a cue steps back down only when the reading is this far beyond its distance | 0.15 m | 0.05 m |

You can type the distances in metres or drag the markers on the diagram. The diagram puts the
wall on the right, so the cues appear in the order a swimmer feels them. The keyboard works too:
arrow keys move a marker, Shift moves it in bigger steps, and Home/End go to its limits. The
striped band behind each marker shows the hysteresis. Each row has a **Try** button that plays
that cue on the pod for 3 s.

**Rules the dashboard enforces before sending** (`zoneProblems()` in `protocol.mjs`, the same
rules as the previous dashboard):

- Slow pulse 0.30–6.00 m, faster pulse 0.20–6.00 m, turn-now 0.10–6.00 m, hysteresis 0–1.00 m,
  in whole millimetres.
- turn < close < range: each cue must start closer to the wall than the one before it.
- The hysteresis must be smaller than the smallest gap between two distances.

Problems are shown on the field to fix. While a marker is dragged, it stays in order and leaves
room for the hysteresis. The firmware itself accepts a wider set (`swim_zones_valid()` plus the
6 m sonar limit). A pod that holds distances outside the dashboard's limits, for example ones
written with nRF Connect, still connects and shows them.

**Saving.** **Save to AquaTap** writes `04 <range, close, turn, hysteresis>` to Control. The pod
validates the distances and stores them in flash. The dashboard then reads the Zones
characteristic back and compares it with what it sent:

| Result | What you see |
| --- | --- |
| Read-back matches | **Saved and confirmed**, with the read-back values and the time |
| Pod refused the write | Error. The pod kept its previous distances and your draft stays for editing |
| Write failed but the read-back matches | Warning: the pod uses the new distances but couldn't store them in flash, so they revert when it restarts |
| Read-back differs | Error, with the pod's values shown under each field |
| Read-back failed | Warning: not confirmed. Use **Re-read** before swimming |

**Re-read** fetches the pod's distances again (it keeps unsaved edits), and **Revert** discards
the edits. You can prepare distances before connecting. The button then reads **Connect to
save**: it connects, keeps your values, and turns back into **Save to AquaTap** for a second click.
For a bench check, use the bucket preset (the sonar only ranges under water), then restore the
pool preset.

## Cue previews and sessions

- **Feel the cues** (Live) and **Try** (Alert zones) write `02 <stage>`: 1 slow pulse, 2 faster
  pulse, 3 turn-now buzz, 4 fault pattern. A preview lasts 3 s, then normal alerts resume.
  **Stop** sends `02 00`, a clear-water preview, which silences the cue for the rest of those 3 s.
- **New session** writes `01`. A real session is first synced and saved in this browser.

## Data and privacy

Snapshots, the pool length and the theme are kept in this browser's local storage
(`aquatap-live-v1:*`), up to 30 snapshots. **Record** keeps motion readings in memory, up to
18,000, until you export them. Exports are JSON (status, motion, laps and alert distances) or CSV
(lap log or recorded readings). Demo and mock files are marked as simulated.

## Developer mock

`index.html?mock` replaces `navigator.bluetooth` with a simulated pod (`tests/mock-bluetooth.mjs`).
It serves the swim service with the firmware's control-parser and zone rules, so the real Bluetooth
client and every screen can be tested without hardware. Add `=reject`, `=flash` or `=mismatch`
(for example `?mock=flash`) to make zone saves fail the way a pod can. A banner marks mock mode.

## Files

| File | Role |
| --- | --- |
| `index.html`, `styles.css` | Markup and design tokens (light and dark), responsive from phone to desktop |
| `app.mjs` | Views, rendering, the zone editor, laps, exports and demo mode |
| `protocol.mjs` | Wire format 1, the zone rules and the command encoder; tested against the firmware's golden vectors |
| `bluetooth.mjs` | Web Bluetooth client: serialized GATT operations, Windows retry and pairing guidance, reconnects, zone save with read-back |
| `zones.mjs` | Zone editor model: presets, cue descriptions, metre parsing and diagram geometry |
| `zone-diagram.mjs` | The zone diagram, read-only on Live and draggable in the editor |
| `simulator.mjs` | Simulated swimmer and packet encoders for the demo and the mock |
| `server.mjs`, `Start-AquaTap.cmd` | Local server (127.0.0.1) and Windows launcher |
| `assets/` | The official AquaTap wordmark, its "A" mark and the favicon, made from the logo in the team's project-overview deck. CSS colours the wordmark and mark through a mask, so they follow the theme |
| `tests/` | Unit tests and the developer mock |

The byte layouts are documented in `aquatap_ble/swim/README.md` and live in
`aquatap_ble/src/swim_packets.c`.

## Tests

```powershell
python tools/test_dashboard_contract.py
```

This runs the firmware's packet tests, which write golden vectors, then
`tools/dashboard_contract.test.mjs` (`protocol.mjs` decodes the firmware's bytes, and every
command the dashboard sends is one the firmware parser accepts), then the unit tests in `tests/`.
To run only the unit tests: `npm test` in this folder, or
`node --test tools/dashboard/tests/protocol.test.mjs tools/dashboard/tests/bluetooth.test.mjs tools/dashboard/tests/zones.test.mjs`.

If the dashboard is deployed or packaged somewhere else, add `--dashboard <folder>` to check that
the copy still carries the same `protocol.mjs`.

## Troubleshooting

- **No device in the picker:** check that Bluetooth is on and the pod is powered and advertising
  (`AquaTap-v<version>`), and that no other app is connected to it.
- **Pairing or "encrypted swim data" errors:** remove the old AquaTap pairing in Windows
  Bluetooth settings, pair again, then reconnect. The error message names the step that failed.
- **"Bluetooth is blocked" banner:** open the page in its own Chrome or Edge tab, not an embedded
  preview, from `http://127.0.0.1:8788` or an HTTPS address.
- **No echo:** normal out of the water. The sensor works but sees no wall.
- **Sonar unavailable / fault ticks:** there is no sensor data. Check the 5 V supply and the
  sensor wiring (`aquatap_ble/swim/README.md`, *Bench check*).
