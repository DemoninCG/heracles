/* Controlled, stateless yes/no questions on actual narrow H requests. */
enum { MAX_Q=64, HEIGHT=4, ORD_H, ORD_S, ORD_BIT, ORD_SEVEN };
typedef struct {
    Board b;
    unsigned tie, node;
    int score, beta;
} Question;
static Question panel[MAX_Q];
static unsigned salt, count_q, worst, eligible_q;
static unsigned question_nodes, question_dumped, question_queries;
static bool dumping;

static void sample_question(const Board *b,int h,int alpha,int beta) {
    if (beta!=alpha+1 || abs(beta)>=27000 || calls[active].auxiliary || !normal(b)) return;
    ++eligible_q;
    unsigned key=shuffle_key(((uint64_t)salt<<32)+turn.nodes);
    if (count_q==MAX_Q && key>=panel[worst].tie) return;
    unsigned i=count_q==MAX_Q ? worst : count_q++;
    panel[i]=(Question){.b=*b,.tie=key,.node=turn.nodes,.score=h,.beta=beta};
    panel[i].b.acc=NULL;
    worst=0;
    for (unsigned k=1;k<count_q;k++) if (panel[k].tie>panel[worst].tie) worst=k;
}

static int halfline(int h,int s,int b) {
    return s>=b?largest(h,b):smallest(h,b-1);
}

static int coarsen(int h,int s,int b,int mode) {
    if (mode==ORD_H) return h;
    if (mode==ORD_S) return s;
    int value=halfline(h,s,b);
    if (mode==ORD_SEVEN)
        for (int k=PT_PAWN;k<=PT_QUEEN;k++)
            value=halfline(value,s,b-1-T_QDELTA-PIECE_VAL_MG[k]);
    return value;
}

static void emit_question(const Board *b,int ply,HMove m,int limit,int h,int s,int v) {
    char fen[192];
    board_to_fen(b,fen,sizeof fen);
    printf("%s[%d,",ply?",":"",ply);
    print_mv(m);
    printf(",\"%s\",%d,%d,%d,%d,%d]",fen,b->halfmove,limit,h,s,v);
}

static bool solve_q(Board *b,HMove prior,int ply,int limit,int mode,bool delta) {
    ++question_nodes;
    bool checked=in_check(b,b->side);
    int h=-SCORE_INF,s=-SCORE_INF,v=-SCORE_INF;
    if (!checked) {
        int pawns=b->pwcount[WHITE]+b->pwcount[BLACK];
        Score value;
        if (pawns==1 && b->npcount[WHITE]+b->npcount[BLACK]==2) {
            h=s=v=probe_kpk(b);
        } else if (!pawns && b->phase<=6 && eval_pawnless_endgame(b,&value)) {
            h=s=v=value;
        } else {
            h=nnue_eval_board(b);
            s=once(b);
            ++question_queries;
            v=coarsen(h,s,limit,mode);
        }
    }
    if (dumping) emit_question(b,ply,prior,limit,h,s,v);
    if (checked && is_repetition_or_fifty(b)) return 0>=limit;
    if (!checked && v>=limit) return true;
    HMove moves[256];
    if (ply==HEIGHT) {
        if (!checked || !movegen_legal(b,moves)) return false;
        return material(b)>=limit;
    }
    int n=movegen_all(b,moves);
    for (int i=0;i<n;i++) {
        HMove m=moves[i];
        if (!checked) {
            if (!MV_IS_TACTICAL(m)) continue;
            if (!MV_IS_PROMO(m) &&
                ((delta && v+PIECE_VAL_MG[victim(b,m)]+T_QDELTA<limit-1) || losing_capture(b,m))) continue;
        }
        Undo u;
        if (!make_move(b,m,&u)) continue;
        bool win=!solve_q(b,m,ply+1,1-limit,mode,delta);
        unmake_move(b,&u);
        if (win) return true;
    }
    return false;
}

static int questions(const char *net) {
    enum { CAP=16384 };
    room=CAP+1;
    calls=calloc(room,sizeof(Call));
    memo=calloc(MEMO_N,sizeof(*memo));
    if (!calls || !memo || !tt_init(1u<<20)) return 2;
    open_teacher(net);
    Board b;
    char buf[8192];
    while (fgets(buf,sizeof buf,stdin)) {
        load(&b,buf);
        salt=b.hash^20261227u;
        count_q=worst=eligible_q=0;
        sampling_q=true;
        tracking=1;
        Result h=cold(&b,CAP);
        tracking=0;
        sampling_q=false;
        Result clean=cold(&b,CAP);
        assert(same(clean,h));
        printf("{\"H\":");output(h);
        printf(",\"eligible\":%u,\"cases\":[",eligible_q);
        for (unsigned j=0;j<count_q;j++) {
            Question *q=panel+j;
            int answers[6];
            unsigned work[6];
            const int mode[]={ORD_H,ORD_S,ORD_BIT,ORD_SEVEN,ORD_S,ORD_BIT};
            for (int k=0;k<6;k++) {
                Board game=q->b;
                question_nodes=0;
                answers[k]=solve_q(&game,MV_NONE,0,q->beta,mode[k],k<4);
                work[k]=question_nodes;
            }
            assert(answers[1]==answers[3] && work[1]==work[3]);
            assert(answers[4]==answers[5] && work[4]==work[5]);
            if (j) printf(",");
            printf("[%u,%d,%d,%d",q->node,q->beta,q->score,once(&q->b));
            for (int k=0;k<6;k++) printf(",%d,%u",answers[k],work[k]);
            if (answers[1]!=answers[2] && question_dumped<20) {
                ++question_dumped;
                dumping=true;
                for (int k=1;k<=2;k++) {
                    Board game=q->b;
                    printf(",[");
                    bool result=solve_q(&game,MV_NONE,0,q->beta,mode[k],true);
                    assert(result==answers[k]);
                    printf("]");
                }
                dumping=false;
            }
            printf("]");
        }
        printf("]}\n");
        fflush(stdout);
    }
    free(memo);
    free(calls);
    tt_free();
    return ferror(stdin)||ferror(stdout);
}

/* Recover the actual move sequence including tactical moves, which the
 * history heuristic does not store. Require a unique legal reconstruction. */
static void reveal(Board *b,unsigned i) {
    const Call *c=calls+i;
    if (c->parent) reveal(b,c->parent);
    HMove edge=0;
    if (c->parent && c->ply!=calls[c->parent].ply) {
        HMove m[256];
        int n=movegen_legal(b,m);
        int matches=0;
        for (int j=0;j<n;j++) {
            Undo u;
            if (!make_move(b,m[j],&u)) abort();
            if (key_of(b)==c->key) {
                edge=m[j];
                ++matches;
            }
            unmake_move(b,&u);
        }
        assert(matches==1);
        Undo u;
        if (!make_move(b,edge,&u)) abort();
    }
    assert(!c->auxiliary && key_of(b)==c->key);
    printf("%s[%u,%d,%d,%d,",c->parent?",":"",i,c->ply,c->depth,c->q);
    print_mv(edge);
    printf(",%d,%d,%d,%u]",c->a,c->b,c->v,c->end);
}

static int witness(const char *net) {
    room=16385;
    calls=calloc(room,sizeof(Call));
    if (!calls || !tt_init(1u<<20)) return 2;
    open_teacher(net);
    char text[8192];
    while (fgets(text,sizeof text,stdin)) {
        int node,change;
        char *pos=strchr(text,'\t');
        if (!pos || sscanf(text,"%d %d",&node,&change)!=2 || node<=0 || node>=16384) return 2;
        Board start;
        load(&start,pos+1);
        tracking=1;
        single_hits=0;
        single_node=change==-31000?0:(unsigned)node;
        delta_cp=change;
        Result r=cold(&start,16384);
        assert(single_hits==(single_node!=0));
        Call *q=calls+node;
        assert(q->q && q->eligible && !q->auxiliary);
        printf("{\"change\":%d,\"result\":",change);output(r);
        printf(",\"path\":[");
        reveal(&start,node);
        char fen[192];
        board_to_fen(&start,fen,sizeof fen);
        printf("],\"fen\":\"%s\",\"clock\":%d,\"h\":%d,\"s\":%d,\"v\":%d,\"subtree\":%u,\"kids\":[",
               fen,start.halfmove,orient(q->h,q->ply),teacher(&start),orient(q->v,q->ply),q->end-(unsigned)node+1);
        int kids=0;
        for (unsigned j=node+1;j<=q->end;j++) if (calls[j].parent==(unsigned)node) {
            if (kids++) printf(",");
            printf("[%u,%d,%u]",j,orient(calls[j].v,q->ply),calls[j].end);
        }
        printf("]}\n");
        fflush(stdout);
    }
    tt_free();
    free(calls);
    return ferror(stdin)||ferror(stdout);
}
