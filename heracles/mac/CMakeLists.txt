cmake_minimum_required(VERSION 3.10)
project(Heracles C)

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
    ../engine/board.c
    ../engine/movegen.c
    ../engine/eval.c
    ../engine/tt.c
    ../engine/book.c
    ../engine/search.c
    heracles.r
)
