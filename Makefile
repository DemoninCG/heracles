CC      := gcc
CFLAGS  := -O3 -march=native -ffp-contract=off -Wall -Wextra -Wno-unused-parameter -Wno-unused-function -std=gnu11
INCS    := -Isrc -Ithird_party/minem/src -Ithird_party/minem/cfg -Ithird_party/m68k_jit
LDFLAGS := -lm

SRC_CORE := \
	src/macplus.c \
	src/via.c \
	src/rtc.c \
	src/kbd.c \
	src/scc.c \
	src/sony.c \
	src/main.c

SRC_MINEM := \
	third_party/minem/src/MINEM68K.c \
	third_party/minem/src/M68KITAB.c

SRC_JIT := \
	third_party/m68k_jit/m68k_decode.c \
	third_party/m68k_jit/m68k_emit.c

ifeq ($(OS),Windows_NT)
SHELL := cmd.exe
.SHELLFLAGS := /D /C
EXE := .exe
BUILD := build/win64
PYTHON ?= python
else
BUILD := build
PYTHON ?= python3
endif

OBJS    := $(patsubst %.c,$(BUILD)/%.o,$(SRC_CORE) $(SRC_MINEM) $(SRC_JIT))
DEPS    := $(OBJS:.o=.d)
DIRS    := $(sort $(patsubst %/,%,$(dir $(OBJS))))
SMOKE   := $(BUILD)/jit_smoke$(EXE)

.PHONY: all host engine check clean mac tuners simple check-simple

all: maxplus$(EXE)

ifeq ($(OS),Windows_NT)
.PHONY: maxplus
maxplus: maxplus.exe
endif

host: all engine

engine:
	$(MAKE) -C heracles/engine all probe

simple:
	$(MAKE) -C research/simple

check-simple:
	$(MAKE) -C research/simple check

mac:
	$(PYTHON) heracles/mac/build_mac.py
	$(PYTHON) heracles/mac/make_dc42.py heracles/build/heracles_boot_800k.dsk heracles/build/heracles_boot_800k.dc42

TUNERS := $(addprefix $(BUILD)/,gen_kpk$(EXE) train_nnue$(EXE) texel_tune$(EXE))
tuners: $(TUNERS)
$(BUILD)/train_nnue$(EXE): THREADS := -fopenmp
$(BUILD)/texel_tune$(EXE): THREADS := -pthread
$(TUNERS): $(BUILD)/%$(EXE): heracles/tuner/%.c | $(DIRS)
	$(CC) $(CFLAGS) $(THREADS) -o $@ $< $(LDFLAGS)

maxplus$(EXE): $(OBJS)
	$(CC) $(CFLAGS) -o $@ $(OBJS) $(LDFLAGS)

$(DIRS):
ifeq ($(OS),Windows_NT)
	@if not exist "$(subst /,\,$@)" mkdir "$(subst /,\,$@)"
else
	@mkdir -p $@
endif

$(BUILD)/%.o: %.c | $(DIRS)
	$(CC) $(CFLAGS) -MMD -MP $(INCS) -c $< -o $@

$(SMOKE): third_party/m68k_jit/tests/jit_smoke.c $(patsubst %.c,$(BUILD)/%.o,$(SRC_JIT)) third_party/m68k_jit/m68k_jit.h
	$(CC) $(CFLAGS) -o $@ $(filter %.c %.o,$^) $(LDFLAGS)

check: host $(SMOKE)
	$(MAKE) -C heracles/engine perft
	"$(SMOKE)"
	$(PYTHON) tests/check_host.py

-include $(DEPS)

clean:
	$(MAKE) -C heracles/engine clean
	$(MAKE) -C research/simple clean
ifeq ($(OS),Windows_NT)
	if exist "build\win64" rmdir /s /q "build\win64"
	if exist maxplus.exe del /q maxplus.exe
else
	rm -rf $(BUILD) maxplus
endif
