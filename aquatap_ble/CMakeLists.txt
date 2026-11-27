# SPDX-License-Identifier: Apache-2.0
#
# AquaTap wearable firmware (Seeed XIAO nRF52840 Sense, nRF Connect SDK).
# Plain bench build:  west build -b xiao_ble/nrf52840/sense aquatap_ble
# FOTA build:         aquatap_ble/fota/build.ps1 (sysbuild with MCUboot)

cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(aquatap)

target_sources(app PRIVATE
  src/main.c
  src/ble_peripheral.c
  src/sys_health.c
  src/fw_policy.c
)

if(CONFIG_AQUATAP_IMU_DEMO)
  target_sources(app PRIVATE src/imu_demo.c src/motion_policy.c)
endif()

if(CONFIG_AQUATAP_LOW_POWER)
  target_sources(app PRIVATE src/power_policy.c)
endif()

if(CONFIG_AQUATAP_SWIM)
  target_sources(app PRIVATE
    src/swim.c
    src/swim_gatt.c
    src/swim_policy.c
    src/swim_packets.c
    src/sonar.c
    src/haptic.c
  )
endif()

if(CONFIG_AQUATAP_SWIM_IMU)
  target_sources(app PRIVATE src/swim_imu.c src/swim_motion_policy.c)
endif()

if(CONFIG_AQUATAP_FOTA)
  target_sources(app PRIVATE src/fw_update.c)
  # img_mgmt.h pulls in MCUboot's bootutil/image.h and mcuboot_config.h.
  target_link_libraries(app PRIVATE MCUBOOT_BOOTUTIL)
endif()

if(CONFIG_AQUATAP_FLEET_DEMO)
  # memfault_metrics_heartbeat_config.def
  zephyr_include_directories(configuration)
  target_sources(app PRIVATE src/fleet.c)
  if(CONFIG_AQUATAP_SWIM)
    target_sources(app PRIVATE src/fleet_swim.c src/swim_telemetry.c)
  endif()
endif()
