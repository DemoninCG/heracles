cmake_minimum_required(VERSION 3.10)
project(Heracles C ASM)

set(CMAKE_C_STANDARD 99)

set(HERACLES_KPK_DTZ_INCLUDE "" CACHE PATH "Directory containing experimental kpk_dtz_data.h")
if(HERACLES_KPK_DTZ_INCLUDE)
    add_definitions(-DHERACLES_KPK_DTZ)
    include_directories("${HERACLES_KPK_DTZ_INCLUDE}")
endif()

option(HERACLES_SMALL_WDL "Use experimental exact three-piece bounds" OFF)
if(HERACLES_SMALL_WDL)
    add_definitions(-DHERACLES_SMALL_WDL -DHERACLES_WDL_CUTOFF)
endif()

add_compile_options(
    -m68000
    -O3
    -fomit-frame-pointer
    -fno-ipa-cp-clone
    -Wall
    -Wextra
)

add_application(Heracles
    TYPE APPL
    CREATOR HRCL
    main_mac.c
    ../engine/engine_unity.c
    m68k_hot.S
    heracles.r
)
