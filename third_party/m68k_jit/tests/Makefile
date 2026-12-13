# tools/m68k_jit/tests: standalone tests of the JIT pieces (the differential fuzz harness is tests/jit_fuzz, built against tools/chess68k's Musashi)
CC ?= gcc
CFLAGS ?= -O2 -std=gnu11 -Wall -Wextra -Wno-unused-parameter
all: build/jit_coverage
build:
	mkdir -p build
build/jit_coverage: jit_coverage.c ../m68k_decode.c ../m68k_jit.h | build
	$(CC) $(CFLAGS) -o $@ jit_coverage.c ../m68k_decode.c
selftest:
	python3 -I x64_selftest.py
.PHONY: all selftest

EMIT ?= ../m68k_emit.c
build/jit_smoke: jit_smoke.c ../m68k_decode.c $(EMIT) ../m68k_jit.h ../x64_emit.h | build
	$(CC) $(CFLAGS) -g -o $@ jit_smoke.c ../m68k_decode.c $(EMIT)

# ---- differential fuzz harness (jit_fuzz.cpp): the JIT (m68k_decode.c + m68k_emit.c) against Musashi from tools/chess68k ----
# make fuzz            builds build/jit_fuzz   (the chess68k objects are built with that directory's own Makefile if missing/stale)
# make fuzz-run N=1000000 SEED=1    runs it
C68K     := ../../chess68k
FZ_CXXFLAGS ?= -O2 -march=native -std=gnu++17 -ffp-contract=off -Wno-unused-parameter -Wno-unused-variable -Wno-unused-but-set-variable -Wno-unused-function -Wno-class-memaccess -Wno-unused-value -Wno-parentheses -Wno-sign-compare -Wno-maybe-uninitialized -Wno-unused-result -Wno-deprecated-declarations -Wno-int-in-bool-context -Wno-unused-label
FZ_INC   := -I$(C68K)/src -I$(C68K)/musashi -I$(C68K)/gen
FZ_OBJS  := $(addprefix $(C68K)/build/,m68kcore.o fastcore.o m68kbus.o m68kglue.o)
fuzz: build/jit_fuzz
c68k-objs:
	$(MAKE) -C $(C68K) build/m68kcore.o build/fastcore.o build/m68kbus.o build/m68kglue.o
build/jit_fuzz.o: jit_fuzz.cpp ../m68k_jit.h | build
	$(CXX) $(FZ_CXXFLAGS) $(FZ_INC) -c jit_fuzz.cpp -o $@
build/fz_decode.o: ../m68k_decode.c ../m68k_jit.h | build
	$(CC) $(CFLAGS) -c ../m68k_decode.c -o $@
build/fz_emit.o: ../m68k_emit.c ../x64_emit.h ../m68k_jit.h | build
	$(CC) $(CFLAGS) -c ../m68k_emit.c -o $@
build/jit_fuzz: build/jit_fuzz.o build/fz_decode.o build/fz_emit.o c68k-objs
	$(CXX) -o $@ build/jit_fuzz.o build/fz_decode.o build/fz_emit.o $(FZ_OBJS)
N ?= 1000000
SEED ?= 1
fuzz-run: build/jit_fuzz
	nice -n 10 build/jit_fuzz -n $(N) -seed $(SEED)
.PHONY: fuzz fuzz-run c68k-objs

# ---- 68000 differential fuzz harness (jit_fuzz68.c): MINEM68K (tools/chess68000) as the oracle, the JIT driven by the real jit_bridge.c ----
# make fuzz68                          builds build/jit_fuzz68
# make fuzz68-run N=1000000 SEED=1     runs it (niced)
MZ        := ../../chess68000
MZ_SRC    := $(MZ)/src
MZ_MINEM  := $(MZ)/minem/src
MZ_CFLAGS := -O3 -march=native -ffp-contract=off -std=gnu11 -w -I$(MZ)/minem/cfg -I$(MZ_MINEM)
FZ68_OBJS := build/fz68_MINEM68K.o build/fz68_M68KITAB.o build/fz68_glue.o build/fz68_jit_bridge.o build/fz68_decode.o build/fz68_emit.o build/jit_fuzz68.o
fuzz68: build/jit_fuzz68
build/fz68_MINEM68K.o: $(MZ_MINEM)/MINEM68K.c $(wildcard $(MZ_MINEM)/*.h) | build
	$(CC) $(MZ_CFLAGS) -Dm68k_reset=minem_m68k_reset -c $< -o $@
build/fz68_M68KITAB.o: $(MZ_MINEM)/M68KITAB.c $(wildcard $(MZ_MINEM)/*.h) | build
	$(CC) $(MZ_CFLAGS) -c $< -o $@
build/fz68_glue.o: $(MZ_SRC)/minem_glue.c $(wildcard $(MZ_MINEM)/*.h) $(MZ_SRC)/machine68.h | build
	$(CC) $(MZ_CFLAGS) -I$(MZ_SRC) -c $< -o $@
build/fz68_jit_bridge.o: $(MZ_SRC)/jit_bridge.c $(wildcard $(MZ_MINEM)/*.h) $(MZ_SRC)/machine68.h ../m68k_jit.h | build
	$(CC) -O3 -march=native -ffp-contract=off -std=gnu11 -Wall -Wextra -Wno-unused-parameter -I$(MZ)/minem/cfg -I$(MZ_MINEM) -I$(MZ_SRC) -I.. -c $< -o $@
build/fz68_decode.o: ../m68k_decode.c ../m68k_jit.h | build
	$(CC) $(CFLAGS) -c ../m68k_decode.c -o $@
build/fz68_emit.o: ../m68k_emit.c ../x64_emit.h ../m68k_jit.h | build
	$(CC) $(CFLAGS) -c ../m68k_emit.c -o $@
build/jit_fuzz68.o: jit_fuzz68.c ../m68k_jit.h | build
	$(CC) -O2 -march=native -std=gnu11 -Wall -Wextra -Wno-unused-parameter -w -I$(MZ)/minem/cfg -I$(MZ_MINEM) -I$(MZ_SRC) -I.. -c jit_fuzz68.c -o $@
build/jit_fuzz68: $(FZ68_OBJS)
	$(CC) -o $@ $(FZ68_OBJS) -lm

# the same harness against a CORRECTED COPY of MINEM68K.c (build/minem_patched/, made by fz68_patch_minem.py; the repo file is not changed):
# the four MINEM behaviours the JIT does not share are fixed there (lazy X after shifts, UNLK A7, LINK A7, PC width). What still differs
# with this build is the JIT / bridge, not the oracle.
build/minem_patched/MINEM68K.c: ../../chess68000/minem/src/MINEM68K.c fz68_patch_minem.py | build
	mkdir -p build/minem_patched
	python3 fz68_patch_minem.py ../../chess68000/minem/src/MINEM68K.c build/minem_patched/MINEM68K.c
build/fz68p_MINEM68K.o: build/minem_patched/MINEM68K.c $(wildcard $(MZ_MINEM)/*.h) | build
	$(CC) $(MZ_CFLAGS) -Dm68k_reset=minem_m68k_reset -c $< -o $@
build/jit_fuzz68_patched: build/fz68p_MINEM68K.o build/fz68_M68KITAB.o build/fz68_glue.o build/fz68_jit_bridge.o build/fz68_decode.o build/fz68_emit.o build/jit_fuzz68.o
	$(CC) -o $@ build/fz68p_MINEM68K.o build/fz68_M68KITAB.o build/fz68_glue.o build/fz68_jit_bridge.o build/fz68_decode.o build/fz68_emit.o build/jit_fuzz68.o -lm
fuzz68-patched: build/jit_fuzz68_patched
.PHONY: fuzz68-patched
N68 ?= 1000000
SEED68 ?= 1
fuzz68-run: build/jit_fuzz68
	nice -n 10 build/jit_fuzz68 -n $(N68) -seed $(SEED68)
.PHONY: fuzz68 fuzz68-run


# the harness against its own stub (every instruction through exec_fallback_1): must report 0 mismatches; with -flatfb it compares exact Musashi with the flat core
build/fz_emit_stub.o: m68k_emit_stub.c ../m68k_jit.h | build
	$(CC) $(CFLAGS) -c m68k_emit_stub.c -o $@
build/jit_fuzz_stub: build/jit_fuzz.o build/fz_decode.o build/fz_emit_stub.o c68k-objs
	$(CXX) -o $@ build/jit_fuzz.o build/fz_decode.o build/fz_emit_stub.o $(FZ_OBJS)
fuzz-stub: build/jit_fuzz_stub
.PHONY: fuzz-stub
