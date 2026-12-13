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

BUILD   := build
OBJS    := $(patsubst %.c,$(BUILD)/%.o,$(SRC_CORE) $(SRC_MINEM) $(SRC_JIT))
DEPS    := $(OBJS:.o=.d)

.PHONY: all clean

all: heracles

heracles: $(OBJS)
	$(CC) $(CFLAGS) -o $@ $(OBJS) $(LDFLAGS)

$(BUILD)/%.o: %.c
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) -MMD -MP $(INCS) -c $< -o $@

-include $(DEPS)

clean:
	rm -rf $(BUILD) heracles
