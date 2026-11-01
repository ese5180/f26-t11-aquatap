cmake_minimum_required(VERSION 3.28.0)

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(aquatap)

target_sources(app PRIVATE src/main.c src/board_io.c src/alert.c)
target_include_directories(app PRIVATE include)
