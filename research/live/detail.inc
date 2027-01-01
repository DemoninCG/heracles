/* Look inside a prepared response without letting any probe change play. */
#include <stddef.h>

typedef struct {
    unsigned index;
    int iteration, age, move, depth, score, flag;
    HMove prev;
} View;
static View *views;
static unsigned n_view;

static void record_entry(const Board *board, unsigned i) {
    int ply = calls[i].ply;
    if (ply>2) return;
    TTEntry *e = tt_probe(board->hash,board->hash_hi);
    View *v = &views[n_view++];
    *v = (View){.index=i,.iteration=turn.iteration,.age=-1,.prev=ply?path[ply-1].move:0};
    if (e) {
        v->age = (g_age-TT_AGE(e)) & 63;
        v->move = e->move;
        v->depth = e->depth;
        v->score = tt_score_to_search(e->score,ply);
        v->flag = TT_FLAG(e);
    }
}

static void show_views(unsigned cap) {
    printf(",\"calls\":[");
    for (unsigned j=0;j<n_view;j++) {
        View v = views[j];
        Call *c = calls+v.index;
        if (j) printf(",");
        printf("[%u,%u,%u,%d,%d,%d,",v.index,c->end,c->parent,v.iteration,c->ply,c->depth);
        print_mv(v.prev);
        printf(",%d,%d,",c->a,c->b);
        if (c->end>=cap) printf("null");
        else printf("%d",c->v);
        printf(",%d,%d,",c->tt_cut,v.age);
        print_mv(v.move);
        printf(",%d,%d,%d,%d,%d]",v.depth,orient(v.score,c->ply),v.flag,c->q,c->auxiliary);
    }
    printf("]");
}

static void memory_mask(const State *a, const State *b, int mask) {
    if (mask<0) {
        new_game();
        return;
    }
    load_state(a);
    if (mask&1) {
        memcpy(g_tt,b->table,sizeof b->table);
        g_age = b->age;
    }
    if (mask&2) memcpy(g_eval_tt,b->evaluation,sizeof b->evaluation);
#define TAKE(bit, field) if (mask&(bit)) \
    memcpy(&memory.field,b->history+offsetof(__typeof__(memory),field),sizeof memory.field)
    TAKE(4,quiet);
    TAKE(8,counter);
    TAKE(16,capture);
    TAKE(32,continuation);
    TAKE(64,pawn_error);
    TAKE(128,sequence_error);
#undef TAKE
}

/* First line: starting FEN and public prefix as in load(). Second line:
 * two budgets and two actual moves. Remaining lines: which private tables
 * come from the second preparation, answer budget, and trace flag. */
static int detail(void) {
    if (!tt_init(1u<<20)) return 2;
    board_init_tables();
    char buf[8192];
    Board b;
    if (!fgets(buf,sizeof buf,stdin)) return 2;
    load(&b,buf);
    unsigned small,big;
    char first[12],reply[12];
    if (scanf("%u %u %11s %11s",&small,&big,first,reply)!=4) return 2;
    static State a,big_state;
    Result one = cold(&b,small);
    save_state(&a);
    Result two = cold(&b,big);
    save_state(&big_state);
    printf("{\"early\":");output(one);
    printf(",\"late\":");output(two);
    printf("}\n");
    Undo u;
    HMove move=move_from_str(&b,first);
    if (!move || !make_move(&b,move,&u)) abort();
    move=move_from_str(&b,reply);
    if (!move || !make_move(&b,move,&u)) abort();
    int mask,trace;
    unsigned cap;
    while (scanf("%d %u %d",&mask,&cap,&trace)==3) {
        assert(mask>=-1 && mask<=255 && cap && cap%64==0);
        Board fresh=b;
        memory_mask(&a,&big_state,mask);
        if (trace && cap+1>room) {
            room=cap+1;
            free(calls);free(views);
            calls=calloc(room,sizeof(Call));
            views=calloc(room,sizeof(View));
            if (!calls || !views) return 2;
        }
        tracking=inspecting=trace;
        n_iter=0;
        n_view=0;
        Result x=choose_move(&fresh,cap,0,keep_iteration);
        tracking=inspecting=0;
        printf("{\"mask\":%d,\"cap\":%u,\"play\":",mask,cap);
        output(x);
        printf(",\"iterations\":[");
        for (int j=0;j<n_iter;j++) {
            Result r=iterations[j];
            if (j) printf(",");
            printf("[");print_mv(r.move);
            printf(",%d,%u]",r.score,(unsigned)r.nodes);
        }
        printf("]");
        if (trace) show_views(cap);
        printf("}\n");
    }
    free(views);
    free(calls);
    tt_free();
    return ferror(stdin) || ferror(stdout);
}
