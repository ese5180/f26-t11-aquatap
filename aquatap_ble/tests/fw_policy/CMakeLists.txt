# SPDX-License-Identifier: Apache-2.0
#
# Host unit tests for the AquaTap firmware update / health policy.
# Build and run from the nRF Connect SDK workspace (Zephyr SDK installed):
#   west build -b native_sim/native/64 <repo>/aquatap_ble/tests/fw_policy -d build-tests
#   ./build-tests/fw_policy/zephyr/zephyr.exe
# (plain native_sim is 32-bit and needs gcc-multilib on the host), or:
#   west twister -T <repo>/aquatap_ble/tests -p native_sim/native/64

cmake_minimum_required(VERSION 3.20.0)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(aquatap_fw_policy_test)

target_sources(app PRIVATE src/main.c ${CMAKE_CURRENT_SOURCE_DIR}/../../src/fw_policy.c)
target_include_directories(app PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/../../src)
