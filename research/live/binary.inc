/* Ask for exactly the distinctions the policy can use at this window. */
enum { QFULL=1, QBITS, QTHIN, QVETO, QGRANT, QOPEN, QSMALL, QMARGIN, QEND };
static const char *const q_names[]={
    "","qfull","qbits","qthin","qveto","qgrant","qopen","qsmall","qmargin"
};
static struct {unsigned narrow,opened,asked,veto,grant,changes;} q_stats;

static int identify_q(const char *name) {
    for (int j=1;j<QEND;j++) if (!strcmp(name,q_names[j])) return j;
    return 0;
}

static int q_answer(const Board *b,int h,int a,int beta) {
    bool narrow=beta==a+1;
    if (narrow) ++q_stats.narrow;
    else ++q_stats.opened;
    if ((!narrow && q_policy!=QFULL && q_policy!=QBITS && q_policy!=QOPEN && q_policy!=QSMALL) ||
        (narrow && q_policy==QOPEN) || (q_policy==QVETO && h<beta) ||
        (q_policy==QGRANT && h>=beta)) return h;
    unsigned n=role.reads[3];
    int s=score_read(b,h,true);
    if (n==role.reads[3]) return h;  /* not a Q-written neural entry */
    ++q_stats.asked;
    bool veto=h>=beta && s<beta, grant=h<beta && s>=beta;
    if (narrow) {
        q_stats.veto+=veto;
        q_stats.grant+=grant;
    }
    int value=s;
    if (q_policy==QSMALL) value=h+clamp(s-h,-64,64);
    else if (q_policy==QMARGIN) value=(veto||grant)?h:s;
    else if (narrow && q_policy!=QFULL) {
        value=veto?a:grant?beta:h;
        assert((value>=beta)==(s>=beta));
    }
    q_stats.changes+=value!=h;
    return value;
}

static void setup_q(void) {
    memset(&role,0,sizeof role);
    memset(&q_stats,0,sizeof q_stats);
    role.mask=8;
    mixing=true;
}

static void binary_turn(Board *b,unsigned cap) {
    if (!memo) memo=calloc(MEMO_N,sizeof(*memo));
    if (!waiting) waiting=calloc(EVAL_TT_SIZE,sizeof(*waiting));
    if (!memo || !waiting) abort();
    memset(memo,0,MEMO_N*sizeof(*memo));
    printf("{\"H\":");
    output(cold(b,cap));
    for (q_policy=1;q_policy<QEND;q_policy++) {
        setup_q();
        Result r=cold(b,cap);
        printf(",\"%s\":[",q_names[q_policy]);
        print_mv(r.move);
        printf(",%d,%d,%u,%u,%u,%u,%u,%u,%u,%u,%u]",r.score,r.depth,(unsigned)r.nodes,
               role.prepared,role.paid,q_stats.narrow,q_stats.opened,q_stats.asked,
               q_stats.veto,q_stats.grant,q_stats.changes);
        assert(role.paid<=q_stats.asked && role.paid<=role.prepared);
    }
    mixing=false;
    q_policy=0;
    printf("}\n");
    fflush(stdout);
}
