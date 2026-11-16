# Run AquaTap's bench work through Hapimatic

The repo now includes the commands an agent can use to build/sign firmware,
copy an application UF2 to an identified XIAO, record a real Saleae device,
and analyze IMU and PPK2 data. Start that agent through **the real Hapimatic
core** so the session shows the requirements, tool calls, measurements and
any fixes. The scripts here do not replace or emulate Hapimatic.

## Choose the host first

The upstream core documents **64-bit Linux with systemd**. This computer's
NCS tools and Logic 2 are on Windows. During preparation, `hapi` was not on
PATH, WSL returned `Wsl/E_ACCESSDENIED` from the ChatGPT execution environment,
and local Logic 2 API connections were denied there. Those observations do
not prove what will work from the operator's own PowerShell window.

The operator has since confirmed that Ubuntu is installed as WSL 2 and starts
with `systemd` from normal PowerShell. Agent sign-in, core installation and
instrument access still need to be checked inside that setup.

Use either the course Linux bench machine with the tools/instruments on that
host, or the course's configured Windows/Linux command bridge. On a split
bench, the agent must run `tools/bench.py` **on the Windows machine attached
to the instruments** through that bridge. Installing the core on a remote
machine does not make its localhost the Windows machine's localhost.

The linked class starter-kit PDF has not been provided in this project, so
the course-specific bridge/account settings are still unknown. We have not
installed a Linux distribution, configured USB passthrough, opened a network
listener, or claimed that a Hapimatic hardware session has run.

## Set up the Windows bench tools

In PowerShell from this repo:

```powershell
./hapimatic/setup-bench.ps1
./build/bench-venv/Scripts/python.exe tools/bench.py status --probe-saleae
```

The setup creates an isolated Python environment and installs the official
`logic2-automation` package. It does not generate signing keys or install
Hapimatic core on Windows. If the dependency download is blocked, rerun the
script from your normal PowerShell session with Internet access.

In Logic 2, enable the **Python automation server on port 10430** under its
Automation settings. The MCP server on 10530 is a separate interface; our
Python capture command uses 10430. A class-provided Saleae MCP connection
can also capture/export data; preserve those tool calls in the same session.

The board's trusted key defaults to
`aquatap_ble/keys/aquatap-signing.pem`. Keep it local and backed up. The runner
uses that existing key and never creates a replacement. Use `--key` before
the subcommand to select a different existing key, and keep the original
checkout available when the agent uses worktrees so it can reach that key.

## Install and start the actual core on Linux

Install/sign in to your agent CLI on the Linux host first. These are the
upstream core's server/session commands, with a helper around installation:

```bash
# Linux with systemd; downloads the official installer, records its hash,
# shows its dry-run plan, then runs it and prepares the Python bench tools.
bash hapimatic/setup-linux.sh --install-core

# Open a new shell, then terminal 1:
hapi server

# Terminal 2, from this checkout:
bash hapimatic/start-session.sh claude
# Or choose codex, gemini or opencode if installed and signed in.
```

Open `http://localhost:3006` and enter the token printed by the core. Keep
that token/settings file out of the repo. In the session, ask the agent to
read [imu-task.md](imu-task.md) or [power-task.md](power-task.md). Use the
course starter kit for access from another computer.

On a Linux bench, activate NCS v3.4.0 before building and supply `--sdk` and
`--key` explicitly. If needed, set `AQUATAP_BENCH_PYTHON` to the intended
Python executable before running the setup helper. The firmware build uses
the same activated interpreter; ensure it has the NCS build dependencies as
well as the Saleae API. A standalone Saleae-only venv may not have west/NCS.
The Linux helper uses `build/bench-venv-linux` so it can share this checkout
with the Windows helper without replacing Windows' `build/bench-venv`.

## Commands available to the agent

In Windows use `./build/bench-venv/Scripts/python.exe` for `python` below; on
Linux use the prepared/activated interpreter. Global options go before the
subcommand. Choose a new run name for each iteration so earlier evidence is
preserved. All action records go to `docs/evidence/hapimatic/<run>/events.jsonl`.

```text
python tools/bench.py status
python tools/bench.py status --probe-saleae

python tools/bench.py --run imu-session-01 build --profile baseline --version 7.0.2
python tools/bench.py --run imu-session-01 flash --profile baseline --mount E:/ --board-id "EXACT Board-ID FROM INFO_UF2.TXT"

python tools/bench.py --run imu-session-01 capture --label stationary
python tools/bench.py --run imu-session-01 capture --label motion
python tools/bench.py --run imu-session-01 analyze
```

`build` archives the package and logs; it keeps normal diagnostics enabled.
The optional DTC crash seen during earlier local builds has not been silently
disabled here. `flash` checks the archived image hash, selected key, UF2
partition bounds and the drive's Board-ID before copying the **application
only**. It does not replace MCUboot or infer a successful boot. The operator
still double-taps reset to expose the UF2 drive, identifies the correct board,
and records the phone's Active/Confirmed image state after reboot. The fresh
USB baseline installation already prepared elsewhere is separate from this
repeatable application-update step.

`capture` asks the official Saleae API for **real devices only**. With more
than one device, pass the exact ID from preflight using `--device`. Defaults
are channels 0-3, 4 MS/s, 10 seconds; `--idle-marker` also records CH4 wired
to XIAO D3. Tell the operator to keep still or move the board before starting
each capture. The command saves the native `.sal`, raw CSV, actual device ID
and hashes. Unsupported settings or missing instruments fail with a journal
entry, without generating substitute data. A saved capture is not overwritten.

To review existing manual captures inside a new session:

```text
python tools/bench.py --run reference-review import-imu --stationary docs/evidence/imu/stationary.csv --motion docs/evidence/imu/motion.csv
python tools/bench.py --run reference-review analyze
```

The journal labels those as **imports**, not new live captures. They help the
agent review the working feature; keep new Hapimatic-driven bench evidence
separate from the original manual recordings.

## PPK2 work

The runner does not provide a PPK2 device driver. Use the course's PPK2 adapter
if available, or have the operator record real matched captures in Power
Profiler while the agent guides the experiment. Keep the adapter/tool log or
record the manual measurement step accurately in the session. Never relabel
an old unrelated power CSV as this board's baseline.

Keep 7.0.2 installed until baseline power is measured. Then build the idle
profile with the same key and a higher version, for example:

```text
python tools/bench.py --run power-session-01 build --profile low-power --version 7.0.3
python tools/bench.py --run power-session-01 power --baseline /path/to/baseline.csv --optimized /path/to/optimized.csv --voltage 5.0
```

For already newer boards, choose higher baseline/optimized versions. Column
names and units can be set with the same options as `tools/compare_power.py`.
See [the power procedure](../docs/low-power-checkoff-2.md) for the 5 V whole-board
wiring, 40 s settling time, matched 70 s captures and selected 60 s comparison.

## What counts as evidence

Keep the **actual session export or screenshots from Hapimatic** alongside
the CLI journal, prompt, source commit, manifests, image state and raw
instrument data. CLI events show what the scripts did; they do not prove
which application launched them. Fields named `hapimatic_session_verified`
remain false because that provenance needs the separate session record.
The existing manual captures and preparation tests do not complete that step.

## What has been checked here

| Check | Result |
| --- | --- |
| Python tests, including build overrides and bench commands | 81 passed |
| Existing real stationary/moving recordings | GPIO and decoded UART checks passed again in the preparation review |
| Windows setup script | PowerShell syntax checked; dependency installation failed in this execution environment |
| Linux scripts and actual core session | Reviewed, but not run; Linux/WSL execution was denied here |
| Live Saleae API capture through this runner | Still needs the package installed, the automation server enabled and a real bench run |
| PPK2 comparison and phone image confirmation | Still need real measurements and screenshots |

References: [upstream core and supported platform](https://github.com/SolidPD/hapimatic-core),
[official installer](https://github.com/SolidPD/hapimatic-core/releases/latest/download/install-hapimatic-v1.sh),
[Saleae Python API](https://docs.saleae.com/automation/guides/getting-started),
[Manager API](https://docs.saleae.com/automation/api/automation/Manager).
