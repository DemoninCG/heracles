/* Counterfactual captures at stand-pat questions. Preserve actual live play,
 * and do all the shadow searches only after the original search is finished. */
typedef struct {
    int16_t x[20];
    uint8_t board[64];
} Quiz;
_Static_assert(sizeof(Quiz)==104,"quiz layout");

typedef struct {
    Board b;
    int h,beta,iteration;
    HMove previous;
    unsigned node;
    bool hit,tactical;
} Frozen;
static Frozen *quiz;
static unsigned offer,kept,query_seed;

static bool suitable(const Board *b,int h,int a,int beta) {
    return b->phase>6 && a+1==beta && abs(beta)<=2000 && abs(h-beta)<=160;
}

static void sample_threshold(const Board *b,int h,int a,int beta,int ply,bool hit) {
    if (!suitable(b,h,a,beta)) return;
    ++offer;
    if (shuffle_key(((uint64_t)query_seed<<32)+turn.nodes)&3) return;
    const Call *c=calls+active;
    assert(active && ply>0 && c->q && c->ply==ply);
    bool tactical=calls[c->parent].q;
    HMove prev=tactical?tactical_in[ply]:path[ply-1].move;
    if (prev) assert(b->sq[MV_TO88(prev)]!=PC_EMPTY && PC_COLOR(b->sq[MV_TO88(prev)])!=b->side);
    quiz[kept]=(Frozen){*b,h,beta,turn.iteration,prev,turn.nodes,hit,tactical};
    quiz[kept++].b.acc=NULL;
}

static bool has_reply(Board *b,int beta,int mode) {
    HMove moves[256];
    int n=movegen_all(b,moves);
    for (int j=0;j<n;++j) {
        HMove m=moves[j];
        if (!MV_IS_TACTICAL(m) || (!MV_IS_PROMO(m) && losing_capture(b,m))) continue;
        Undo u;
        if (!make_move(b,m,&u)) continue;
        bool result=solve_q(b,m,1,1-beta,mode,false);
        unmake_move(b,&u);
        if (!result) return true;
    }
    return false;
}

static int thresholds(const char *net,const char *destination) {
    enum { N=16384 };
    room=N+1;
    calls=calloc(room,sizeof(*calls));
    quiz=calloc(room,sizeof(*quiz));
    memo=calloc(MEMO_N,sizeof(*memo));
    if (!calls || !quiz || !memo || !tt_init(1u<<20)) return 2;
    open_teacher(net);
    FILE *out=fopen(destination,"wb");
    if (!out) return 2;
    char text[8192];
    while (fgets(text,sizeof text,stdin)) {
        Board root;
        char *begin=strchr(text,'\t');
        if (!begin) return 2;
        *begin++=0;
        int id=atoi(text);
        if (id<0 || id>32767) return 2;
        load(&root,begin);
        query_seed=root.hash^2026122706u;
        offer=kept=0;
        tracking=1;
        sampling_threshold=true;
        Result r=cold(&root,N);
        sampling_threshold=false;
        tracking=0;
        assert(same(r,cold(&root,N)));
        for (unsigned k=0;k<kept;k++) {
            Frozen *p=quiz+k;
            Board b=p->b;
            const Call *c=calls+p->node;
            assert(!in_check(&b,WHITE) && !in_check(&b,BLACK) && c->eligible);
            int fresh=nnue_eval_board(&b),s=once(&b);
            question_nodes=0;
            int ch=has_reply(&b,p->beta,ORD_H);
            int nh=question_nodes;
            question_nodes=0;
            b=p->b;
            int cs=has_reply(&b,p->beta,ORD_S);
            int ns=question_nodes;
            assert(nh<32768 && ns<32768);
            int v=c->end>=N?-31000:orient(c->v,c->ply);
            Quiz q={.x={id,p->node,p->iteration,c->ply,b.phase,b.side,p->beta,p->h,fresh,s,material(&b),
                        (int16_t)p->previous,ch,cs,nh,ns,v,p->hit,p->tactical,c->auxiliary}};
            for (int i=0;i<64;i++) q.board[i]=b.sq[SQ88_TBL[i]];
            if (fwrite(&q,sizeof q,1,out)!=1) abort();
        }
        printf("[%d,%u,%u,",id,offer,kept);
        print_mv(r.move);
        printf(",%d,%d,%u]\n",r.score,r.depth,(unsigned)r.nodes);
        fflush(stdout);
    }
    free(quiz);free(memo);free(calls);
    tt_free();
    return fclose(out) || ferror(stdin) || ferror(stdout);
}
