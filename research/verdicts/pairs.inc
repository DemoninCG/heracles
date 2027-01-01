/* Pair two Q queries at the same scout threshold but below distinct first
 * moves. Matching, eligibility and the reservoir depend on H alone. */
typedef struct {unsigned count, left, right;} Contrast;

static void endpoint(const Board *b,unsigned i) {
    const Call *c=calls+i;
    Board child=*b;
    printf("{\"path\":[");
    reveal(&child,i);
    char fen[192];
    board_to_fen(&child,fen,sizeof fen);
    int h=nnue_eval_board(&child);
    int s=teacher(&child);
    Board flipped=child;
    flipped.side^=1;
    flipped.ep_sq=SQ_NONE;
    assert(!in_check(&child,WHITE) && !in_check(&child,BLACK));
    int hp=nnue_eval_board(&flipped);
    int sp=teacher(&flipped);
    printf("],\"fen\":\"%s\",\"clock\":%d,\"k\":%d,\"h\":%d,\"value\":%d,"
           "\"fresh\":%d,\"s\":%d,\"hp\":%d,\"sp\":%d,\"mat\":%d,\"phase\":%d}",
           fen,child.halfmove,c->b,c->h,c->v,orient(h,c->ply),orient(s,c->ply),
           orient(hp,c->ply),orient(sp,c->ply),orient(material(&child),c->ply),child.phase);
}

static int verdict_pairs(const char *net) {
    room=16385;
    calls=calloc(room,sizeof(Call));
    if (!calls || !tt_init(1u<<20)) return 2;
    open_teacher(net);
    char buf[8192];
    while (fgets(buf,sizeof buf,stdin)) {
        Board b;
        load(&b,buf);
        last=(Attempt){0};
        tracking=1;
        Result r=cold(&b,16384);
        tracking=0;
        assert(same(r,cold(&b,16384)));
        unsigned kept[16384],n=0;
        Contrast cell[4]={0};
        for (unsigned j=last.first+1;j<=last.end;j++) {
            const Call *c=&calls[j];
            if (!c->eligible || c->auxiliary || !c->proposal || c->b!=c->a+1 ||
                abs(c->b)>=27000 || abs(c->h-c->b)>160) continue;
            unsigned k;
            for (k=0;k<n;k++) {
                const Call *d=&calls[kept[k]];
                if (c->b==d->b && c->proposal==d->proposal && c->key==d->key) break;
            }
            if (k<n) continue;
            for (k=0;k<n;k++) {
                const Call *d=&calls[kept[k]];
                if (c->b!=d->b || c->proposal==d->proposal ||
                    !((c->key^d->key)&UINT64_C(0x0000ffffffffffff))) continue;
                int group=2*((c->ply^d->ply)&1)+((c->h>=c->b)!=(d->h>=d->b));
                Contrast *g=cell+group;
                uint64_t seed=(uint64_t)(b.hash^20261227u)<<32;
                uint32_t rand=shuffle_key(seed+(uint64_t)group*100000000u+(++g->count));
                if (((uint64_t)rand*g->count)>>32) continue;
                g->left=kept[k];
                g->right=j;
            }
            kept[n++]=j;
        }
        printf("{\"H\":");output(r);
        printf(",\"kept\":%u,\"cells\":[",n);
        for (int k=0;k<4;k++) {
            const Contrast *g=cell+k;
            printf("%s[%u",k?",":"",g->count);
            if (g->count) {
                printf(","); endpoint(&b,g->left);
                printf(","); endpoint(&b,g->right);
            }
            printf("]");
        }
        printf("]}\n");
        fflush(stdout);
    }
    free(calls);
    tt_free();
    return ferror(stdin)||ferror(stdout);
}
