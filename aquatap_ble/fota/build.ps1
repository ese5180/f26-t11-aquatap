param([string]$Sdk = 'C:\ncs\v3.4.0', [string]$Toolchain = 'C:\ncs\toolchains\dcbdc366a1', [ValidateSet(1, 2, 3, 4, 5, 6)][int]$Version = 1)
$ErrorActionPreference = 'Stop'
$appRoot = Split-Path $PSScriptRoot -Parent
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
$keyDir = Join-Path $appRoot 'keys'
New-Item -ItemType Directory -Force -Path $keyDir | Out-Null
$keyPath = Join-Path $keyDir 'aquatap-signing.pem'
if (!(Test-Path -LiteralPath $keyPath)) {
    if ($Version -ne 1) { throw 'Existing signing key required for an update. Restore it; do not generate a new key.' }
    python "$Sdk\bootloader\mcuboot\scripts\imgtool.py" keygen -k $keyPath -t ecdsa-p256
    if ($LASTEXITCODE) { throw 'Key generation failed' }
}
$configRoot = $PSScriptRoot.Replace('\', '/')
$env:AQUATAP_SIGNING_KEY = $keyPath.Replace('\', '/')
$sysConfig = (Get-Content "$PSScriptRoot/sysbuild.conf" -Raw).Replace('$(AQUATAP_SIGNING_KEY)', $env:AQUATAP_SIGNING_KEY)
$sysConfigPath = (Join-Path $keyDir 'sysbuild.generated.conf').Replace('\', '/')
if (!(Test-Path -LiteralPath $sysConfigPath) -or [IO.File]::ReadAllText($sysConfigPath) -ne $sysConfig) {
    [IO.File]::WriteAllText($sysConfigPath, $sysConfig)
}
$appConfig = (Get-Content "$PSScriptRoot/app.conf" -Raw).Replace('AquaTap-OTA-v1', "AquaTap-OTA-v$Version").Replace('"1.0.0"', "`"$Version.0.0`"")
$buildDir = Join-Path $appRoot 'build-fota'
if ($Version -ge 3) {
    $cloudKey = (Get-Content (Join-Path $keyDir 'nrf-cloud-project-key.txt') -Raw).Trim()
    if ($cloudKey -notmatch '^[A-Za-z0-9]{32}$') { throw 'Cloud project key must contain 32 alphanumeric characters.' }
    $appConfig += "`n" + (Get-Content "$PSScriptRoot/cloud.conf" -Raw)
    $appConfig += "`nCONFIG_MEMFAULT_NCS_PROJECT_KEY=`"$cloudKey`"`nCONFIG_MEMFAULT_NCS_FW_VERSION=`"$Version.0.0`"`n"
    $buildDir = Join-Path $appRoot 'build-cloud'
}
$appConfigPath = (Join-Path $keyDir "app-v$Version.generated.conf").Replace('\', '/')
if ($Version -ge 5) {
    $appConfig += "`n" + (Get-Content "$PSScriptRoot/fleet.conf" -Raw)
}
$appOverlay = "$configRoot/app.overlay"
if ($Version -eq 6) {
    $appConfig = $appConfig.Replace('CONFIG_MEMFAULT_RAM_BACKED_COREDUMP=y', 'CONFIG_MEMFAULT_RAM_BACKED_COREDUMP=n')
    $appConfig = $appConfig.Replace('CONFIG_MEMFAULT_RAM_BACKED_COREDUMP_SIZE=16384', 'CONFIG_MEMFAULT_NCS_INTERNAL_FLASH_BACKED_COREDUMP=y')
    $appOverlay = "$configRoot/app-v6.overlay"
}
if (!(Test-Path -LiteralPath $appConfigPath) -or [IO.File]::ReadAllText($appConfigPath) -ne $appConfig) {
    [IO.File]::WriteAllText($appConfigPath, $appConfig)
}
west build -d $buildDir -b xiao_ble/nrf52840/sense --sysbuild $appRoot -- `
    "-DSB_CONF_FILE=$sysConfigPath" `
    "-USB_CONFIG_BOOT_SIGNATURE_KEY_FILE" `
    "-DEXTRA_CONF_FILE=$appConfigPath" `
    "-DDTC_OVERLAY_FILE=$appOverlay" `
    "-Dmcuboot_EXTRA_CONF_FILE=$configRoot/mcuboot.conf" `
    "-Dmcuboot_DTC_OVERLAY_FILE=$configRoot/mcuboot.overlay"
if ($LASTEXITCODE) { throw 'FOTA build failed' }
python "$PSScriptRoot/package.py" $Sdk $Version
if ($LASTEXITCODE) { throw 'FOTA package validation failed' }
