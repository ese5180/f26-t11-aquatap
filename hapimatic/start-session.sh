#!/usr/bin/env bash
# Start the real Hapimatic agent wrapper; this does not emulate Hapimatic.
set -euo pipefail
repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
agent="${1:-claude}"
if [[ "$(uname -s)" != Linux || ! -d /run/systemd/system ]]; then
  echo 'Hapimatic core currently supports Linux with systemd. Use the course Linux host or its configured bridge.' >&2
  exit 1
fi
if ! command -v hapi >/dev/null 2>&1; then
  echo 'Hapimatic is not installed. Follow hapimatic/README.md on the Linux host first.' >&2
  exit 1
fi
case "$agent" in claude|codex|gemini|opencode) ;; *) echo 'Choose claude, codex, gemini or opencode.' >&2; exit 1 ;; esac
if ! command -v "$agent" >/dev/null 2>&1; then
  echo "Install and sign in to $agent on this Linux host first." >&2
  exit 1
fi
cd -- "$repo"
echo 'Start hapi server in another terminal, then open http://localhost:3006.'
echo 'In the session, ask the agent to read hapimatic/imu-task.md or hapimatic/power-task.md.'
if [[ "$agent" == claude ]]; then exec hapi; else exec hapi "$agent"; fi
