/* Deferred guest implementation. */
static inline uint16_t rc_current(const Board *b,HMove m) {
    return rc_cur[(MV_TO88(m)<<7)|b->sq[MV_FROM88(m)]];
}
static inline int16_t *rc_cell(PlyRec *p,int i,int current) {
    int prev=p[-(1<<i)].dest;
    return prev ? &continuation[i][16384+(int16_t)(rc_prev[prev]^current)/2] : 0;
}
static inline void rc_reward(const Board *b,PlyRec *p,HMove m,int16_t bonus) {
    int key=rc_current(b,m);
    history_cell(&HISTORY(b->side,m),bonus,abs(bonus)<<3,bonus>0);
    bonus=bonus*T_CONTB/4;
    for (int i=0;i<3;i++) {
        int16_t *h=rc_cell(p,i,key);
        int16_t t=i==2 ? bonus*3/4 : bonus;
        if (h) history_cell(h,t,abs(t)<<3,t>0);
    }
}
static S_NOINLINE void learn_quiets(const Board *b,int ply,HMove winner,
                                    const HMove *tried,int n,int16_t bonus) {
    rc_reward(b,&PLY(ply),winner,bonus);
    for (int i=0;i<n;i++) rc_reward(b,&PLY(ply),tried[i],-bonus*T_MALUS/4);
}
AB_LINK int16_t rc_score(PlyRec *p,int16_t value,uint16_t key) {
    int s=value;
    for (int i=0;i<3;i++) {
        int16_t *h=rc_cell(p,i,key);
        if (h) s+=i==2 ? (3*(int)*h)>>2 : *h;
    }
    return s/5;
}
AB_LINK S_NOINLINE uint32_t rc_partition(const Board *b,PlyRec *p,HMove *moves,
                                         int16_t *scores,int count,const int16_t *hist) {
    int pos=0,neg=count,i=0;
    while (i<neg) {
        HMove m=moves[i];
        int16_t v=rc_score(p,2*hist[HC_IDX(m)],rc_current(b,m));
        if (v>0) {
            moves[i++]=moves[pos]; moves[pos]=m; scores[pos++]=v;
        } else if (v<0) {
            moves[i]=moves[--neg]; moves[neg]=m; scores[neg]=v;
        } else ++i;
    }
    return ((uint32_t)neg<<16)|pos;
}
static uint32_t order_quiets(const Board *b,int ply,HMove *moves,int16_t *scores,int count,const int16_t *hist) {
    return rc_partition(b,&PLY(ply),moves,scores,count,hist);
}
