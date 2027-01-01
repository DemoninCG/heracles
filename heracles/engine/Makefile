CC = gcc
# The three flags select Heracles 3.6; without them the source builds an older engine.
HERACLES_CFLAGS = -DHERACLES_V33 -DC3=3 -DQ_MARGIN=31
CFLAGS = -O3 -Wall -Wextra -std=c99 $(HERACLES_CFLAGS)
ifeq ($(OS),Windows_NT)
SHELL := cmd.exe
.SHELLFLAGS := /D /C
EXE := .exe
endif

all: heracles_uci$(EXE)

ifeq ($(OS),Windows_NT)
.PHONY: heracles_uci probe
heracles_uci: heracles_uci.exe
probe: probe.exe
endif

# engine_unity.c includes the other sources, so they are compiled together.
heracles_uci$(EXE): $(wildcard *.c *.h)
	$(CC) $(CFLAGS) engine_unity.c uci.c -o $@

probe$(EXE): ../trials/probe.c $(wildcard *.c *.h)
	$(CC) $(CFLAGS) -DRELEASE_PROBE -DPROBE_1MB -I. $< -o $@

perft: heracles_uci$(EXE)
	$(if $(EXE),,./)$< perft

bench: heracles_uci$(EXE)
	$(if $(EXE),,./)$< bench 7

clean:
ifeq ($(OS),Windows_NT)
	if exist heracles_uci.exe del /q heracles_uci.exe
	if exist probe.exe del /q probe.exe
	if exist *.o del /q *.o
else
	rm -f *.o heracles_uci probe
endif

.PHONY: all perft bench clean
