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
# Optional extra compiler flags for exact codegen experiments (empty in releases).
if(DEFINED ENV{HERACLES_CFLAGS} AND NOT "$ENV{HERACLES_CFLAGS}" STREQUAL "")
    separate_arguments(HERACLES_EXTRA UNIX_COMMAND "$ENV{HERACLES_CFLAGS}")
    add_compile_options(${HERACLES_EXTRA})
endif()

add_application(Heracles
    TYPE APPL
    CREATOR HRCL
    main_mac.c
    ../engine/engine_unity.c
    m68k_hot.S
    core68k.S
    heracles.r
)
add_library(s19crt STATIC crt_inflate.c crt_wrap.S)
set_target_properties(s19crt PROPERTIES OUTPUT_NAME retrocrt ARCHIVE_OUTPUT_DIRECTORY "${CMAKE_CURRENT_BINARY_DIR}/s19")
target_compile_options(s19crt PRIVATE -Os)
target_link_libraries(Heracles PRIVATE "-Wl,--whole-archive" s19crt "-Wl,--no-whole-archive")
target_link_options(Heracles PRIVATE
    "LINKER:--mac-strip-macsbug"
    "LINKER:--wrap=RETRO68LOADSEGMENT"
    "LINKER:--mac-segments"
    "LINKER:${CMAKE_CURRENT_SOURCE_DIR}/segs.txt"
)

# Hand-written ab_entry (mac/ab_entry.S) only when -DAB_ASM is requested; default
# builds stay byte-identical to X01.
if("$ENV{HERACLES_CFLAGS}" MATCHES "AB_ASM")
    target_sources(Heracles PRIVATE ab_entry.S)
endif()
