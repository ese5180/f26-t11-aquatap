<#
.SYNOPSIS
  Builds and packages the AquaTap FOTA firmware (MCUboot + signed application)
  for the Seeed XIAO nRF52840 Sense with nRF Connect SDK v3.4.0.

.DESCRIPTION
  Run from PowerShell in any directory:

    ./aquatap_ble/fota/build.ps1                          # BLE variant, version from aquatap_ble/VERSION
    ./aquatap_ble/fota/build.ps1 -Fleet                   # + Memfault metrics, flash coredumps, diagnostic service (FLEET.md)
    ./aquatap_ble/fota/build.ps1 -Imu                     # + onboard IMU bench feature and Saleae markers (docs/imu-checkoff-1.md)
    ./aquatap_ble/fota/build.ps1 -LowPower                # IMU + automatic idle mode (docs/low-power-checkoff-2.md)
    ./aquatap_ble/fota/build.ps1 -Swim                    # sonar wall alerts + DRV2605L haptics + lap log (swim/README.md)
    ./aquatap_ble/fota/build.ps1 -Cloud                   # + nRF Cloud / Memfault OTA only (CLOUD.md)
    ./aquatap_ble/fota/build.ps1 -Version 6.9.0           # test image with an explicit (e.g. lower) version
    ./aquatap_ble/fota/build.ps1 -Passkey 482913          # authenticated pairing with a fixed passkey
    ./aquatap_ble/fota/build.ps1 -KeyDirectory ./aquatap_ble/keys/new-xiao-B3E0490E1C63B4D0
                                                          # sign for a board installed with another key
    ./aquatap_ble/fota/build.ps1 -NewKey                  # ONLY for a brand-new installation: generates a signing key

  MVP release (swim + IMU + signed OTA + Memfault; docs/mvp/RELEASE.md):

    ./aquatap_ble/fota/build.ps1 -Swim -Fleet -KeyDirectory <board key dir> `
        -ExpectKeyFingerprint 3ca7f11c3ec1e915 -Release [-AllowPlaceholderCloudKey]

  -ExpectKeyFingerprint  refuse to package unless the signing key is the one the
                         board's MCUboot trusts; the output is then "installable"
  -Release               also stage the installable files in build/releases/
  -AllowPlaceholderCloudKey
                         build a cloud/fleet image without a Memfault project key
                         (fota/cloud-key.example.txt). Uploads from it are
                         rejected: it cannot demonstrate live cloud data.
  -CloudKeyFile          project key file (default <key dir>/nrf-cloud-project-key.txt,
                         then aquatap_ble/keys/nrf-cloud-project-key.txt; never committed)

  Outputs (after package.py validated signature, version, addresses and the
  security-relevant configuration) land in <build dir>/install/:

    00-aquatap-<ver>-usb-install.uf2   MCUboot + application in one UF2: first installation
                                       and the only way to move a board to this flash layout
    01-mcuboot.uf2                     bootloader alone (reinstall after a mcuboot.conf change)
    02-aquatap-<ver>-signed.uf2        application alone, USB UF2
    aquatap-<ver>.signed.bin           application, BLE update through nRF Connect Device Manager
    aquatap-<ver>-dfu.zip / .elf       cloud/fleet variants: OTA payload and symbol file
    manifest.json                      versions, SHA-256 of every file, configuration evidence

  The private signing key (default aquatap_ble/keys/aquatap-signing.pem) is
  never generated for an update: a board's MCUboot only accepts images signed
  with the key it was installed with. Keep keys out of Git (ignored) and
  distribute them privately to the teammates who sign updates.

  Long paths: if the compiler fails on path length, copy the repository to a
  short path such as C:\ncs\tmp and build from there (package.py follows the
  directory name).
#>
param(
    [string]$Sdk = 'C:\ncs\v3.4.0',
    [string]$Toolchain = 'C:\ncs\toolchains\dcbdc366a1',
    [ValidatePattern('^(|\d+\.\d+\.\d+)$')][string]$Version = '',
    [switch]$Cloud,
    [switch]$Fleet,
    [switch]$Imu,
    [switch]$LowPower,
    [switch]$Swim,
    [ValidateRange(0, 999999)][int]$Passkey = 0,
    [string]$KeyDirectory = '',
    [string]$BuildDirectory = '',
    [switch]$NewKey,
    [switch]$Pristine,
    [ValidatePattern('^(|[0-9a-f]{16})$')][string]$ExpectKeyFingerprint = '',
    [switch]$Release,
    [switch]$AllowPlaceholderCloudKey,
    [string]$CloudKeyFile = ''
)
$ErrorActionPreference = 'Stop'
$Sdk = [IO.Path]::GetFullPath($Sdk)
$Toolchain = [IO.Path]::GetFullPath($Toolchain)
if (!(Test-Path -LiteralPath (Join-Path $Sdk '.west/config'))) {
    throw "-Sdk must name the nRF Connect SDK west workspace root: $Sdk"
}

$appRoot = Split-Path $PSScriptRoot -Parent
$configRoot = $PSScriptRoot.Replace('\', '/')
if ($Fleet) { $Cloud = $true }
if ($LowPower) { $Imu = $true }
if ($Swim -and $Imu) { throw '-Swim cannot be combined with -Imu/-LowPower: both profiles use UART0.' }

# --- nRF Connect SDK toolchain environment -----------------------------------
$tcEnv = Get-Content "$Toolchain\environment.json" -Raw | ConvertFrom-Json
foreach ($entry in $tcEnv.env_vars) {
    if ($entry.type -eq 'relative_paths') {
        $value = ($entry.values | ForEach-Object { Join-Path $Toolchain $_ }) -join ';'
        if ($entry.existing_value_treatment -eq 'prepend_to') {
            $value += ';' + [Environment]::GetEnvironmentVariable($entry.key)
        }
    } else { $value = $entry.value }
    [Environment]::SetEnvironmentVariable($entry.key, $value, 'Process')
}
$env:ZEPHYR_BASE = "$Sdk\zephyr"

# --- Version -------------------------------------------------------------------
# aquatap_ble/VERSION is the single source of truth: Zephyr derives the image
# version signed into the MCUboot header and the DIS firmware revision from it,
# and the Memfault firmware version (cloud release name) follows it as well.
# -Version overrides them for test images (lower versions for the downgrade
# rejection test, for example) without touching the file.
$versionInfo = @{}
foreach ($line in Get-Content (Join-Path $appRoot 'VERSION')) {
    if ($line -match '^\s*(\w+)\s*=\s*(\S*)\s*$') { $versionInfo[$Matches[1]] = $Matches[2] }
}
$fileVersion = '{0}.{1}.{2}' -f $versionInfo['VERSION_MAJOR'], $versionInfo['VERSION_MINOR'], $versionInfo['PATCHLEVEL']
if ($Version) {
    $effectiveVersion = $Version
    $imageVersion = "$Version+0"
    Write-Host "Building TEST image version $imageVersion (VERSION file says $fileVersion)"
} else {
    $effectiveVersion = $fileVersion
    $imageVersion = "$fileVersion+$($versionInfo['VERSION_TWEAK'])"
    Write-Host "Building version $imageVersion from aquatap_ble/VERSION"
}

# --- Signing key -----------------------------------------------------------------
$keyDir = if ($KeyDirectory) { [IO.Path]::GetFullPath($KeyDirectory) } else { Join-Path $appRoot 'keys' }
New-Item -ItemType Directory -Force -Path $keyDir | Out-Null
$keyPath = Join-Path $keyDir 'aquatap-signing.pem'
if (!(Test-Path -LiteralPath $keyPath)) {
    if (!$NewKey) {
        throw "Signing key $keyPath is missing. Restore the key of the target board (an installed MCUboot only " +
              "accepts images signed with it), or point -KeyDirectory at it. Use -NewKey only for a board that " +
              "gets a fresh MCUboot installation over USB."
    }
    python "$Sdk\bootloader\mcuboot\scripts\imgtool.py" keygen -k $keyPath -t ecdsa-p256
    if ($LASTEXITCODE) { throw 'Key generation failed' }
    Write-Warning "Generated a NEW signing key at $keyPath. Back it up now; boards installed with it cannot be updated without it."
} elseif ($NewKey) {
    throw "-NewKey refused: $keyPath already exists. Delete it deliberately if you really want a new key."
}
$env:AQUATAP_SIGNING_KEY = $keyPath.Replace('\', '/')

# --- Generated configuration ------------------------------------------------------
$variant = if ($Fleet) { 'fleet' } elseif ($Cloud) { 'cloud' } else { 'fota' }
if ($Imu) { $variant += '-imu' }
if ($LowPower) { $variant += '-lowpower' }
if ($Swim) { $variant += '-swim' }
$buildDir = if ($BuildDirectory) { [IO.Path]::GetFullPath($BuildDirectory) } else { Join-Path $appRoot "build-$variant" }
# Memfault (cloud/fleet) implies CONFIG_BUILD_OUTPUT_META: after linking, Zephyr
# runs zephyr_module.py from the build directory and asks west for the
# workspace there. A different west workspace above the build directory (for
# example a stray %USERPROFILE%\.west) is then used instead of the SDK's, and
# the step fails on its uncloned projects (WinError 267). Stop early instead.
if ($Cloud) {
    # West uses the nearest .west above the working directory: check only that one.
    $probe = Split-Path $buildDir -Parent
    while ($probe) {
        if (Test-Path -LiteralPath (Join-Path $probe '.west') -PathType Container) {
            if ([IO.Path]::GetFullPath($probe).TrimEnd('\') -ne $Sdk.TrimEnd('\')) {
                throw "West workspace '$probe' encloses the build directory, so the Memfault build-metadata step would use it " +
                      "instead of $Sdk. Pass -BuildDirectory outside it, e.g. C:\ncs\tmp\aquatap-$variant."
            }
            break
        }
        $probe = Split-Path $probe -Parent
    }
}
# A pristine west build removes its entire build directory. Keep configuration
# beside it so -Pristine cannot erase the files supplied to CMake.
$genDir = Join-Path (Split-Path $buildDir -Parent) ('build-config-' + (Split-Path $buildDir -Leaf))
New-Item -ItemType Directory -Force -Path $genDir | Out-Null

function Write-IfChanged([string]$Path, [string]$Content) {
    if (!(Test-Path -LiteralPath $Path) -or [IO.File]::ReadAllText($Path) -ne $Content) {
        [IO.File]::WriteAllText($Path, $Content)
    }
}

$sysConfig = (Get-Content "$PSScriptRoot/sysbuild.conf" -Raw).Replace('$(AQUATAP_SIGNING_KEY)', $env:AQUATAP_SIGNING_KEY)
$sysConfigPath = (Join-Path $genDir 'sysbuild.conf').Replace('\', '/')
Write-IfChanged $sysConfigPath $sysConfig

$appConfig = Get-Content "$PSScriptRoot/app.conf" -Raw
if ($Version) {
    $appConfig += "`n# build.ps1 -Version override`n"
    $appConfig += "CONFIG_MCUBOOT_IMGTOOL_SIGN_VERSION=`"$imageVersion`"`n"
    $appConfig += "CONFIG_BT_DIS_FW_REV_STR=`"$imageVersion`"`n"
}
if ($Passkey -gt 0) {
    # The encrypted-link permissions are Kconfig choices: drop them before the
    # authenticated ones are added, or Kconfig reports conflicting assignments.
    $appConfig = ($appConfig -split "`n" | Where-Object {
        $_ -notmatch '^CONFIG_MCUMGR_TRANSPORT_BT_PERM_RW_ENCRYPT=y' -and $_ -notmatch '^CONFIG_BT_IAS_SEC_ENC=y'
    }) -join "`n"
    $appConfig += "`n" + (Get-Content "$PSScriptRoot/security-passkey.conf" -Raw)
    $appConfig += "`nCONFIG_AQUATAP_PAIRING_PASSKEY=$Passkey`n"
}
if ($Cloud) {
    $cloudKeyPath = if ($CloudKeyFile) { [IO.Path]::GetFullPath($CloudKeyFile) } else { Join-Path $keyDir 'nrf-cloud-project-key.txt' }
    if (!$CloudKeyFile -and !(Test-Path -LiteralPath $cloudKeyPath)) { $cloudKeyPath = Join-Path $appRoot 'keys/nrf-cloud-project-key.txt' }
    $cloudKey = if (Test-Path -LiteralPath $cloudKeyPath) { (Get-Content $cloudKeyPath -Raw).Trim() } else { '' }
    $cloudKeyPlaceholder = $false
    if ($cloudKey -notmatch '^[A-Za-z0-9]{32}$') {
        if (!$AllowPlaceholderCloudKey) {
            throw "No 32-character Memfault project key in $cloudKeyPath. Put the key there (see fota/cloud-key.example.txt), " +
                  'or pass -AllowPlaceholderCloudKey for an image that cannot upload to the cloud.'
        }
        # Must match PLACEHOLDER_CLOUD_KEY in package.py.
        $cloudKey = 'AQUATAP_PLACEHOLDER_PROJECT_KEY'
        $cloudKeyPlaceholder = $true
        Write-Warning 'Building with the PLACEHOLDER Memfault project key: Memfault rejects uploads from this image, so live cloud data cannot be verified with it.'
    }
    $appConfig += "`n" + (Get-Content "$PSScriptRoot/cloud.conf" -Raw)
    $appConfig += "`nCONFIG_MEMFAULT_NCS_PROJECT_KEY=`"$cloudKey`"`nCONFIG_MEMFAULT_NCS_FW_VERSION=`"$effectiveVersion`"`n"
}
if ($Fleet) {
    $appConfig += "`n" + (Get-Content "$PSScriptRoot/fleet.conf" -Raw)
}
if ($Imu) {
    $appConfig += "`n" + (Get-Content (Join-Path $appRoot 'imu/checkoff.conf') -Raw)
}
if ($LowPower) {
    $appConfig += "`n" + (Get-Content (Join-Path $appRoot 'power/low-power.conf') -Raw)
}
if ($Swim) {
    $appConfig += "`n" + (Get-Content (Join-Path $appRoot 'swim/swim.conf') -Raw)
}
$appConfigPath = (Join-Path $genDir 'app.conf').Replace('\', '/')
Write-IfChanged $appConfigPath $appConfig

# --- Build (sysbuild: MCUboot + application) --------------------------------------
$appOverlays = "$configRoot/app.overlay"
if ($Imu) { $appOverlays += ";$($appRoot.Replace('\', '/'))/imu/checkoff.overlay" }
if ($Swim) { $appOverlays += ";$($appRoot.Replace('\', '/'))/swim/swim.overlay" }
$westArgs = @('build', '-d', $buildDir, '-b', 'xiao_ble/nrf52840/sense', '--sysbuild', $appRoot)
if ($Pristine) { $westArgs += @('-p', 'always') }
$westArgs += @(
    '--',
    "-DSB_CONF_FILE=$sysConfigPath",
    '-USB_CONFIG_BOOT_SIGNATURE_KEY_FILE',
    "-DEXTRA_CONF_FILE=$appConfigPath",
    "-DDTC_OVERLAY_FILE=$appOverlays",
    "-Dmcuboot_EXTRA_CONF_FILE=$configRoot/mcuboot.conf",
    "-Dmcuboot_DTC_OVERLAY_FILE=$configRoot/mcuboot.overlay"
)
# Run west in the selected SDK, without changing the caller's directory (which
# would also change where a caller's Tee-Object writes a relative log path).
python -c "import subprocess,sys; raise SystemExit(subprocess.call([sys.executable,'-m','west',*sys.argv[2:]], cwd=sys.argv[1]))" $Sdk @westArgs
if ($LASTEXITCODE) { throw 'FOTA build failed' }

# --- Validate and package ---------------------------------------------------------
$packageArgs = @("$PSScriptRoot/package.py", '--sdk', $Sdk, '--build', $buildDir, '--key', $keyPath,
                 '--version', $effectiveVersion, '--image-version', $imageVersion)
if ($Cloud) { $packageArgs += '--cloud' }
if ($Fleet) { $packageArgs += '--fleet' }
if ($Passkey -gt 0) { $packageArgs += '--authenticated' }
if ($Imu) { $packageArgs += '--imu' }
if ($LowPower) { $packageArgs += '--low-power' }
if ($Swim) { $packageArgs += '--swim' }
if ($Cloud -and $cloudKeyPlaceholder) { $packageArgs += '--cloud-key-placeholder' }
if ($ExpectKeyFingerprint) { $packageArgs += @('--expect-key-fingerprint', $ExpectKeyFingerprint) }
if ($Release) {
    if (!$ExpectKeyFingerprint) { throw '-Release needs -ExpectKeyFingerprint: only images signed with the key the board trusts are releases.' }
    $releaseName = "aquatap-$effectiveVersion-$variant" + $(if ($Cloud -and $cloudKeyPlaceholder) { '-placeholder-cloud-key' } else { '' })
    $packageArgs += @('--release-dir', (Join-Path (Split-Path $appRoot -Parent) "build/releases/$releaseName"))
}
python @packageArgs
if ($LASTEXITCODE) { throw 'FOTA package validation failed' }
