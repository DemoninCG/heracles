/* Coupled call traces of baseline and the eight frozen 1-cp disturbances. */
typedef struct {
    uint64_t key;
    unsigned end;
    int depth,ply,iteration,first,q,auxiliary;
    int a,b,v;
    HMove proposed;
} Footprint;
static Footprint *trail;

static void capture_trail(unsigned n) {
    int first=0,iteration=0;
    for (unsigned i=1;i<=n;i++) {
        const Call *c=calls+i;
        if (!c->parent) {
            first=i;
            iteration=c->depth;
        }
        trail[i]=(Footprint){c->key,c->end,c->depth,c->ply,iteration,first,c->q,c->auxiliary,
                              c->a,c->b,c->v,c->proposal};
    }
}

static void print_stage(const Call *c) {
    if (!c) {printf("null");return;}
    printf("[%d,%d,%d,%d,%d,%d,%d,",c->depth,c->ply,c->q,c->auxiliary,c->a,c->b,c->v);
    print_mv(c->proposal);
    printf("]");
}

static void fragility(Board *b,unsigned cap) {
    if (!trail) trail=calloc(room,sizeof(*trail));
    if (!trail) abort();
    printf("{");
    tracking=1;
    unsigned n=0;
    for (int k=-1;k<8;k++) {
        noise=k<0?0:k&1?-1:1;
        if (k>=0) salt_noise=UINT64_C(2026122709)*(1+2*(k/2));
        new_game();
        n_iter=0;
        Result r=choose_move(b,cap,0,keep_iteration);
        if (k<0) {
            n=r.nodes;
            capture_trail(n);
            printf("\"H\":");
        } else printf(",\"n1_%d\":",k);
        printf("{\"result\":");output(r);
        printf(",\"steps\":[");
        for (int j=0;j<n_iter;j++) {
            Result v=iterations[j];
            if (j) printf(",");
            printf("[");print_mv(v.move);printf(",%d,%d,%u]",v.score,v.depth,(unsigned)v.nodes);
        }
        printf("]");
        if (k>=0) {
            unsigned first=1,window=0;
            for (;first<=n && first<=r.nodes;first++) {
                const Call *c=calls+first;
                Footprint *p=trail+first;
                if (c->key!=p->key || c->q!=p->q || c->depth!=p->depth || c->ply!=p->ply ||
                    c->auxiliary!=p->auxiliary || c->proposal!=p->proposed) break;
                if (!window && (c->a!=p->a || c->b!=p->b)) window=first;
            }
            printf(",\"different\":%u,\"window\":%u",first,window);
            if (first<=n && first<=r.nodes) {
                Footprint *p=trail+first;
                Call c={.depth=p->depth,.ply=p->ply,.q=p->q,.auxiliary=p->auxiliary,
                        .a=p->a,.b=p->b,.v=p->v,.proposal=p->proposed};
                printf(",\"at\":[%d,%d,%u,",p->iteration,p->first,trail[p->first].end);
                print_stage(&c);printf(",");print_stage(calls+first);printf("]");
            }
        }
        printf("}");
    }
    tracking=noise=0;
    printf("}\n");
    fflush(stdout);
}
