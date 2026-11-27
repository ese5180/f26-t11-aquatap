#!/usr/bin/env bash
# Install the upstream core only when explicitly requested on its supported host.
set -euo pipefail
repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ "$(uname -s)" != Linux || ! -d /run/systemd/system ]]; then
  echo 'Use a 64-bit Linux host running systemd, as documented by Hapimatic core.' >&2
  exit 1
fi
case "${1:---check}" in
  --install-core)
    command -v curl >/dev/null || { echo 'Install curl first.' >&2; exit 1; }
    install_dir="$repo/build/hapimatic-installer"
    mkdir -p -- "$install_dir"
    installer="$install_dir/install-hapimatic-v1.sh"
    curl --fail --show-error --location --proto '=https' --tlsv1.2 \
      https://github.com/SolidPD/hapimatic-core/releases/latest/download/install-hapimatic-v1.sh \
      --output "$installer"
    sha256sum "$installer" > "$installer.sha256"
    bash "$installer" --dry-run
    bash "$installer"
    ;;
  --check) ;;
  *) echo 'Usage: bash hapimatic/setup-linux.sh [--check|--install-core]' >&2; exit 1 ;;
esac
python_command="${AQUATAP_BENCH_PYTHON:-python3}"
if [[ "${1:---check}" == --check ]]; then
  "$python_command" "$repo/tools/bench.py" status
  exit 0
fi
# Keep the Linux environment separate from setup-bench.ps1's Windows venv.
linux_venv="$repo/build/bench-venv-linux"
"$python_command" -m venv "$linux_venv"
"$linux_venv/bin/python" -m pip --isolated install --disable-pip-version-check \
  --no-input --retries 0 --timeout 15 --index-url https://pypi.org/simple \
  -r "$repo/hapimatic/requirements.txt"
"$linux_venv/bin/python" "$repo/tools/bench.py" status
echo 'Open a new shell after installation, sign in to your chosen agent, then follow hapimatic/README.md.'
