/* Run without any archives. Test a re-entrant update and eligibility changes. */
int main(void) {
    for (int h=-1024;h<=1024;h++) for (int b=-372;b<=372;b++) {
        assert(updated(h,b,8)==gravity(h,b));
        int floor_decay=h*abs(b)/1024;
        if (h<0 && (h*abs(b))%1024) --floor_decay;
        for (int m=0;m<=16;m++) {
            int expected=h+(b<0?-1:1)*(abs(b)*m/8)-floor_decay;
            assert(updated(h,b,m)==clamp(expected,-1024,1024));
        }
    }
    for (int i=0;i<16;i++) {
        int d=(i&8)?3:1, err=(i&4)?64:63, change=(i&1)?1:-1;
        assert(context(d,err,change,(i>>1)&1)==i);
        assert(context(d,-err,-change,(i>>1)&1)==i);
    }
    Board b;
    board_set_startpos(&b);
    reset_trace();
    memset(factor,8,sizeof factor);
    g_ram_mode=4;
    clear_history();
    Snapshot outer,inner;
    capture_view(&outer,&b,0,0,0);
    /* Same keys, child teaches first. On parent return, its residual is
     * relative to its saved evaluation; the write uses the child's new cell. */
    capture_view(&inner,&b,0,0,0);
    note_result(&inner,&b,0,3,TT_LOWER,0,200);
    learn_error(&b,0,3,200);
    assert(corrected(&b,0,0)>10);
    note_result(&outer,&b,0,3,TT_LOWER,0,10);
    learn_error(&b,0,3,10);
    capture_view(&outer,&b,0,0,corrected(&b,0,0));
    check_tables();
    for (int p=0;p<NMODELS;p++) assert(taught[p]==2 && outer.ref[p]==outer.ref[0]);
    /* Current eligibility differs on a lower bound for model 2. */
    outer.ref[2]=-50;
    note_result(&outer,&b,0,2,TT_LOWER,0,0);
    assert(taught[0]==2 && taught[1]==2 && taught[2]==3 && taught[3]==2);
    assert(slot(&b,2)==2 && slot(&b,3)==3);
    b.side=BLACK;
    assert(slot(&b,2)==3 && slot(&b,3)==2);
    puts("Integer updates, signs, saved reference, changed eligibility and side roles passed.");
    return 0;
}
