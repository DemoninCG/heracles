#include <stdio.h>
#include "engine_unity.c"

int main(void)
{
    Board b;
    char line[256];
    board_init_tables();
    book_seed(321217);
    book_ensure_init();
    for (unsigned i = 0; i < BOOK_COUNT; i++)
        printf("%08x %04x %02x\n", g_book_hash[i], g_book_move[i], g_book_meta[i]);
    while (fgets(line, sizeof line, stdin)) {
        if (!board_set_fen(&b, line)) return 2;
        printf("%04x", book_probe_mode(&b, BOOK_MODE_BEST));
        for (int i = 0; i < 8; i++) printf(" %04x", book_probe_mode(&b, BOOK_MODE_VARIED));
        puts("");
    }
}
