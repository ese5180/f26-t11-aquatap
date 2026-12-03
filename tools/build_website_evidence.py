"""Build the report's plot from saved real GPIO captures, without accessing hardware."""
from pathlib import Path
import csv
import hashlib
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs/evidence/hapimatic/imu-checkoff-1-20261116"
OUTPUT = ROOT / "website/assets/evidence"
OUTPUT.mkdir(parents=True, exist_ok=True)

def read_json(name):
    return json.loads((SOURCE / name).read_text(encoding="utf-8-sig"))

stationary = read_json("stationary-gpio.json")
motion = read_json("motion-gpio.json")
uart = read_json("motion-uart.json")
raw = SOURCE / "motion.csv"
digest = hashlib.sha256(raw.read_bytes()).hexdigest()
assert digest == motion["sha256"], "Source capture differs from the analyzed capture"
assert stationary["passed"] and motion["passed"] and uart["passed"]

transitions = []
previous = None
with raw.open(newline="", encoding="utf-8-sig") as handle:
    for row in csv.DictReader(handle):
        state = (int(row["Channel 0"]), int(row["Channel 1"]))
        if state != previous:
            transitions.append((float(row["Time [s]"]), *state))
            previous = state

first_event = next(t for t, _, event in transitions if event == 1)
start = max(0, first_event - .1)
end = start + 1.2
before = max(i for i, row in enumerate(transitions) if row[0] <= start)
after = next(i for i, row in enumerate(transitions) if row[0] >= end)
window = transitions[before:after + 1]
with (OUTPUT / "motion-window.csv").open("w", newline="", encoding="utf-8") as handle:
    writer = csv.writer(handle)
    writer.writerow(["Time [s]", "Channel 0", "Channel 1"])
    writer.writerows(window)

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "svg.fonttype": "none"})
fig, axes = plt.subplots(2, 1, figsize=(10, 3.75), sharex=True)
fig.patch.set_facecolor("#ffffff")
times = [row[0] for row in window]
for i, (axis, color, title) in enumerate(zip(axes, ["#087c81", "#0b2030"], ["D0 · Acquisition", "D1 · Motion output"])):
    axis.step(times, [row[i + 1] for row in window], where="post", color=color, linewidth=1.4)
    axis.set_ylim(-.18, 1.4)
    axis.set_yticks([0, 1], labels=["Low", "High"])
    axis.set_title(title, loc="left", fontsize=11, color="#0b2030", pad=5)
    axis.set_xlim(start, end)
    axis.grid(axis="x", color="#d5dfdf", linewidth=.5)
    axis.spines[["top", "right", "left"]].set_visible(False)
    axis.spines["bottom"].set_color("#d5dfdf")
    axis.tick_params(colors="#526773", labelsize=10, length=0)
axes[1].set_xlabel("Time in original capture (seconds)", color="#526773", fontsize=10)
fig.suptitle("Measured IMU waveform · November 16, 2026 · firmware 7.0.3", x=.10, ha="left", fontsize=12, fontweight="bold", color="#0b2030")
fig.subplots_adjust(left=.10, right=.98, bottom=.17, top=.79, hspace=.7)
fig.savefig(OUTPUT / "imu-trace.svg", metadata={"Date": None, "Description": "Real Saleae GPIO data; source capture SHA-256 " + digest})
plt.close(fig)
svg_path = OUTPUT / "imu-trace.svg"
svg_path.write_text("\n".join(line.rstrip() for line in svg_path.read_text(encoding="utf-8").splitlines()) + "\n", encoding="utf-8")

summary = {
    "label": "Real historical bench evidence; not final swim validation",
    "date": "2026-11-16",
    "firmware_version": "7.0.3",
    "source_directory": SOURCE.relative_to(ROOT).as_posix(),
    "motion_capture_sha256": digest,
    "plot_window_seconds": [start, end],
    "plot_note": "Only Channel 0/1 state changes are retained. Boundary rows are original observations immediately outside the plot window.",
    "stationary_gpio": stationary,
    "motion_gpio": motion,
    "motion_uart": {key: uart[key] for key in ["framing_errors", "complete_sample_records", "accepted_triggers", "gpio_motion_rises", "trigger_deltas_mg", "min_trigger_spacing_ms", "policy_replay_errors", "capture_duration_s", "passed", "scope"]},
    "limitations": ["Historical accelerometer-only bench profile", "Not sonar, haptic motor, waterproofing, pool or final-release cloud validation", "Original captures remain in the course repository"],
}
(OUTPUT / "imu-evidence.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"output": str(OUTPUT), "source_sha256_verified": True, "plot_window_seconds": [start, end], "source_transition_rows": len(window)}, indent=2))
