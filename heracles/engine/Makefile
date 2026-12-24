CC = gcc
# The three flags select Heracles 3.6; without them the source builds an older engine.
HERACLES_CFLAGS = -DHERACLES_V33 -DC3=3 -DQ_MARGIN=31
CFLAGS = -O3 -Wall -Wextra -std=c99 $(HERACLES_CFLAGS)

all: heracles_uci

# engine_unity.c includes the other sources, so they are compiled together.
heracles_uci: $(wildcard *.c *.h)
	$(CC) $(CFLAGS) engine_unity.c uci.c -o $@

perft: heracles_uci
	./heracles_uci perft

bench: heracles_uci
	./heracles_uci bench 7

clean:
	rm -f *.o heracles_uci

.PHONY: all perft bench clean
