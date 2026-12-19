/* D61: between searches only. Indices 0..7 use the full TT with a
   bit per full history. 8 and 9 repeat the two early-TT controls. */
static void compare_histories(Board *b, unsigned cap, const char *move, const char *reply)
{
    unsigned quiet=0,after_decay=0;
    for (int color=0;color<2;++color)
        for (int from=0;from<64;++from)
            for (int to=0;to<64;++to) {
                int a=saved[0].quiet[color][from][to];
                int z=saved[1].quiet[color][from][to];
                quiet+=a!=z;
                after_decay+=(a>>2)!=(z>>2);
            }
    printf("H %u %u\n",quiet,after_decay);
    Board target;
    for (int j=0;j<10;++j) {
        int mask=j<8 ? j : (j==9 ? 7 : 0);
        int table=j<8;
        const Snapshot *q=saved+(mask&1), *c=saved+((mask>>1)&1);
        const Snapshot *k=saved+((mask>>2)&1);
        resume_at(b,table|(mask&4 ? 2 : 0));
        memcpy(g_ctx.history,q->quiet,sizeof q->quiet);
        memcpy(g_ctx.cap_hist,c->capture,sizeof c->capture);
        play_real(b,move);
        play_real(b,reply);
        if (!j) {
            target=*b;
            survey(b);
            *b=target;
        } else same(&target,b);
        assert(!memcmp(g_ctx.history,q->quiet,sizeof q->quiet));
        assert(!memcmp(g_ctx.cap_hist,c->capture,sizeof c->capture));
        assert(!memcmp(g_ctx.countermove,k->counter,sizeof k->counter));
        assert(!memcmp(g_tt,saved[table].tt,sizeof saved[table].tt));
        run_to(b,cap,0,(char)('0'+j));
    }
}
