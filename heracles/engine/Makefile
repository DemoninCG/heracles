CC = gcc
CFLAGS = -O3 -Wall -Wextra -std=c99 -I.

SRCS = board.c movegen.c nnue.c eval.c tt.c book.c search.c uci.c
OBJS = $(SRCS:.c=.o)

all: heracles_uci

heracles_uci: $(OBJS)
	$(CC) $(CFLAGS) -o $@ $(OBJS)

%.o: %.c types.h board.h movegen.h nnue.h eval.h tt.h book.h search.h
	$(CC) $(CFLAGS) -c $< -o $@

perft: heracles_uci
	./heracles_uci perft

bench: heracles_uci
	./heracles_uci bench 7

clean:
	rm -f $(OBJS) heracles_uci

.PHONY: all perft bench clean
