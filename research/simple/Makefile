CC = gcc
CFLAGS = -O2 -std=c11 -Wall -Wextra
ENGINE = ../../heracles/engine
SHARED = $(ENGINE)/board.c $(ENGINE)/movegen.c $(ENGINE)/tt.c
PLAYER = search.c history.c evaluation.c
ifeq ($(OS),Windows_NT)
SHELL := cmd.exe
.SHELLFLAGS := /D /C
EXE := .exe
PYTHON ?= python
else
PYTHON ?= python3
endif

.PHONY: all clean check
all: build/simple$(EXE)

build/simple$(EXE): uci.c $(PLAYER) $(SHARED) $(ENGINE)/eval.c $(wildcard *.h $(ENGINE)/*.h) Makefile | build
	$(CC) $(CFLAGS) -I$(ENGINE) -DHERACLES_V33 -DC3=3 -DQ_MARGIN=31 uci.c $(PLAYER) $(SHARED) -o $@

build:
	mkdir build

check: all
	$(PYTHON) check.py

clean:
ifeq ($(OS),Windows_NT)
	if exist build\simple.exe del /q build\simple.exe
else
	rm -f build/simple
endif
