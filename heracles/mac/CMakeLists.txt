cmake_minimum_required(VERSION 3.10)
project(Heracles C ASM)

set(CMAKE_C_STANDARD 99)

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
