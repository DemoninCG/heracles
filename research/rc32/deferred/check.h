/* Archived representation checks, outside the fixed-work study. */
static void exercise(const char *fen, const char *move) {
    Board b;
    Undo u, n;
    assert(board_set_fen(&b,fen));
    root_keys(&b);
    HMove m = move_from_str(&b,move);
    assert(m && rc_make(&b,m,&u));
    make_null_move(&b,&n);
    check_keys(&b);
    unmake_null_move(&b,&n);
    rc_unmake(&b,&u);
}

int main(void) {
    nnue_init();
    clear_history();
    test_interval();
    for (uint32_t i=0;i<1024;i++) for (uint32_t j=0;j<1024;j++) {
        uint32_t z = (i*2654435761u) ^ (j*40503u);
        assert(!i || prev2[i]);
        assert(cont_id(i,j) == ((z ^ (z>>15)) & 32767u));
    }
    for (int x=-38000;x<=38000;x++) {
        int c4 = x>0 ? 8000 : -8000;
        assert(divide5(x - 3*c4/4,c4) == x/5);
        assert(((uint32_t)abs(x)*26215u>>17)==(uint32_t)abs(x/5));
    }
    for (int c=-8000;c<=8000;c++) for (int h=-32000;h<=32000;h+=64)
        assert(divide5(h,c) == (h+((3*c)>>2))/5);
    for (int j=0;j<6;j++) for (int x=-1024;x<=1024;x++) {
        int v=raw_cell(weight[j]*x,j);
        assert(v==x);
        for (int b=-372;b<=372;b++) {
            int16_t ref=x;
            ram_grav(&ref,b,1024,10);
            assert(raw_cell(weight[j]*gravity(v,b),j)==ref);
        }
    }
    exercise("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1","e1g1");
    exercise("r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1","e8c8");
    exercise("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1","e5d6");
    exercise("1r2k3/P7/8/8/8/8/8/4K3 w - - 0 1","a7b8n");
    exercise("4k3/8/8/8/8/8/p7/4K3 b - - 0 1","a2a1q");
    puts("Passed: 1048576 indices, 76001 numerators, 16017001 rounding cases, 6x2049x745 correction updates, castle/EP/promotion/null/undo");
    return 0;
}
