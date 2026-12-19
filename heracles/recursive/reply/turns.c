/* Host-only common-line experiment. Warm is the complete R01 image.
 * A forced pair of played moves separates consecutive search turns. */
static char played[4][8];
static unsigned eight;
static void iteration(int d, Score s, uint32_t n, uint32_t ticks, HMove m)
{
    (void)s; (void)ticks; (void)m;
    if (d==8) eight=n;
}

static void advance(int turn)
{
    for (int i=2*turn;i<2*turn+2;i++) {
        HMove m=move_from_str(&live,played[i]);
        Undo u;
        assert(m && make_move(&live,m,&u));
    }
}

static void one_turn(int arm, int cap)
{
    SearchLimits lim={.max_nodes=cap,.info_fn=iteration};
    SearchResult r;
    char u[8];
    active=arm;
    eight=0;
    memset(&meter,0,sizeof meter);
    uint32_t hash=live.hash;
    uint16_t hi=live.hash_hi;
    search_go(&live,&lim,&r);
    assert(r.best_move && r.nodes>0 && r.nodes<=(unsigned)cap);
    assert(live.hash==hash && live.hash_hi==hi);
    Undo undo;
    assert(make_move(&live,r.best_move,&undo));
    unmake_move(&live,&undo);
    move_to_str(r.best_move,u);
    printf("[\"%s\",%d,%d,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u]",u,r.score,r.depth,
           r.nodes,eight,meter.reads,meter.duels,meter.swaps,meter.tested,
           meter.less,meter.more,meter.checked,meter.stale,meter.writes);
}

static void probe(void)
{
    static __typeof__(warm) first, last;
    char line[128];
    assert(fgets(line,sizeof line,stdin));
    assert(sscanf(line,"%7s%7s%7s%7s",played[0],played[1],played[2],played[3])==4);
    snapshot();
    first=warm;
    printf("[");
    for (int j=0;j<2;j++) {
        int cap=j ? 98304 : 16384;
        if (j) printf(",");
        printf("[");
        for (int k=0;k<ARMS;k++) {
            if (k) printf(",");
            printf("[");
            warm=first;
            restore();
            one_turn(k,cap);
            if (k<TRAJECTORIES) {
                advance(0);
                printf(",");
                one_turn(k,cap);
                advance(1);
                snapshot();
                if (!k) last=warm;
                printf(",");
                one_turn(k,cap);
                if (k && MIX) {
                    restore(); /* active history, X01 now */
                    printf(",");
                    one_turn(0,cap);
                    assert(last.b.hash==live.hash && last.b.hash_hi==live.hash_hi);
                    warm=last;
                    restore(); /* X01 history, active now */
                    printf(",");
                    one_turn(k,cap);
                }
            }
            printf("]");
        }
        printf("]");
    }
    puts("]");
    warm=first;
    restore();
    active=0;
}
