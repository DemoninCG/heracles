/* Deferred release-search RC32. Four doubled 14-bit keys per ply, no change
 * to the accumulator or Board ABI. The upper half of PCSQ_TBL is a parallel
 * array: two long-word XORs per piece-square, including the moving kings. */
AB_LINK int16_t correction[10][16384];
AB_LINK uint16_t rc_prev[1024], rc_cur[16384];
AB_LINK int16_t rc_zero[32768];
AB_LINK int16_t rc_div[1024];
static uint16_t rc_piece[16][128];
static void corr_scale_init(void) {
    static int ready;
    if (ready) return;
    for (unsigned i=0;i<1024;i++) {
        uint32_t a=i*2654435761u, x=i*40503u;
        rc_prev[i]=((a^(a>>15))<<1)^32768;
        rc_cur[(SQ88_TBL[i&63]<<7)|(i>>6)]=(x^(x>>15))<<1;
        rc_div[i]=((int)i-512)/5;
    }
    for (int pc=1;pc<=14;pc++) for (int s=0;s<64;s++) {
        int sq=SQ88_TBL[s], t=PC_TYPE(pc);
        uint32_t h=PCSQ_TBL[pc][sq].zob;
        uint16_t k=((h^(h>>14))&16383u)<<1;
        rc_piece[pc][sq]=k;
        uint16_t v[4]={0,0,0,0};
        if (t==PT_PAWN) v[0]=k;
        else {
            if (t==PT_KING || t==PT_BISHOP || t==PT_KNIGHT) v[1]=k;
            v[2+PC_COLOR(pc)]=k;
        }
        memcpy(&PCSQ_TBL[pc+16][sq],v,8);
    }
    ready=1;
}
static inline void rc_xor(PlyRec *p,int pc,int sq) {
    uint16_t k=rc_piece[pc][sq];
    int t=PC_TYPE(pc);
    if (t==PT_PAWN) p->key[0]^=k;
    else {
        p->key[2+PC_COLOR(pc)]^=k;
        if (t==PT_KING || t==PT_BISHOP || t==PT_KNIGHT) p->key[1]^=k;
    }
}
static void rc_rescan(const Board *b,PlyRec *p) {
    memset(p->key,0,8);
    for (int i=0;i<64;i++) {
        int sq=SQ88_TBL[i];
        if (b->sq[sq]) rc_xor(p,b->sq[sq],sq);
    }
}
AB_LINK void rc_delta(PlyRec *p,const NnueAcc *a) {
    memcpy(p[1].key,p->key,8);
    rc_xor(p+1,a->mv_pc,a->mv_from);
    rc_xor(p+1,a->mv_to_pc,a->mv_to);
    if (a->cap_pc) rc_xor(p+1,a->cap_pc,a->cap_sq);
    if (a->rk_pc) {
        rc_xor(p+1,a->rk_pc,a->rk_from);
        rc_xor(p+1,a->rk_pc,a->rk_to);
    }
    p->dest=a->mv_to_pc*64+SQ64_TBL[a->mv_to];
}
static inline void corr_push(const Board *b,int ply) {
    rc_delta(&PLY(ply),b->acc);
}
static inline int rc_seq(const PlyRec *p,int n) {
    int last=p[-1].dest, prev=p[-n].dest;
    return last && prev ? ((prev<<4)^last) : -1;
}
static Score corr_read(const Board *b,int ply,Score raw) {
    if (raw>=SCORE_MATE_IN_MAX || raw<=-SCORE_MATE_IN_MAX) return raw;
    PlyRec *p=&PLY(ply);
    int sum=0;
    for (int i=0;i<4;i++) sum+=correction[4*b->side+i][p->key[i]>>1];
    int j=rc_seq(p,2), k=rc_seq(p,4);
    if (j>=0) sum+=correction[8][j];
    if (k>=0) sum+=correction[9][k];
    int v=raw+(sum>>8);
    return v>=SCORE_MATE_IN_MAX?SCORE_MATE_IN_MAX-1:v<=-SCORE_MATE_IN_MAX?1-SCORE_MATE_IN_MAX:v;
}
static inline void rc_set(int16_t *ptr,int16_t b,int16_t inv,int16_t w) {
    int16_t h=(int16_t)(*ptr*inv);
    int16_t m=(b<0?-b:b)<<6;
    int16_t v=h+b-(((int32_t)h*m)>>16);
    *ptr=v*w;
}
AB_LINK void rc_teach(PlyRec *p,int16_t side,int16_t depth,int16_t best,int16_t eval) {
    int diff=(int)best-eval;
    int q=diff>=2048?256:diff<=-2048?-256:((int16_t)diff*(depth+1))/8;
    if (!q) return;
    int16_t b=q>256?256:q< -256?-256:q;
    int16_t (*c)[16384]=correction+4*side;
    int16_t mi=b*150/128, np=b*186/128, ct=b*140/128;
    rc_set(&c[0][p->key[0]>>1],b,-4369,15);
    rc_set(&c[1][p->key[1]>>1],mi,-29789,11);
    rc_set(&c[2][p->key[2]>>1],np,20165,13);
    rc_set(&c[3][p->key[3]>>1],np,20165,13);
    int j=rc_seq(p,2), k=rc_seq(p,4);
    if (j>=0) rc_set(&correction[8][j],ct,-29127,9);
    if (k>=0) rc_set(&correction[9][k],ct,-29127,9);
}
static void corr_learn(const Board *b,int ply,int16_t depth,Score best,Score eval) {
    rc_teach(&PLY(ply),b->side,depth,best,eval);
}
