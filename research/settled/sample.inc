/* Keep the actual stand-pat board and the exact leaves determining the H
 * and S answers in the same tactical game. Emitted as little-endian rows. */
#include "records.h"
typedef struct {
    int value;
    Stop leaf;
    uint16_t moves[DEEP_Q];
} LineValue;
typedef struct {LineValue h,s;} Both;
static unsigned tree_work,static_work;

/* kind: 0 regular, 1 ending rule, 2 check horizon, 3 mate, 4 repetition */
static Stop encode_stop(Board *b,int depth,int kind,int value) {
    Stop r={.mat=material(b),.phase=b->phase,.side=b->side,.rights=b->castle,
            .ep=b->ep_sq,.clock=b->halfmove,.depth=depth,.kind=kind};
    for (int j=0;j<64;j++) r.pc[j]=b->sq[SQ88_TBL[j]];
    if (!kind) {
        int n=b->pwcount[0]+b->pwcount[1];
        Score special;
        if (n==1 && b->npcount[0]+b->npcount[1]==2) {
            value=probe_kpk(b);
            r.kind=1;
        } else if (!n && b->phase<=6 && eval_pawnless_endgame(b,&special)) {
            value=special;
            r.kind=1;
        }
    }
    if (r.kind) r.h=r.s=value;
    else {
        ++static_work;
        assert(!b->acc);
        r.h=nnue_eval_board(b);
        r.s=once(b);
    }
    return r;
}

static void improve_line(LineValue *best,const LineValue *reply,int ply,HMove m) {
    if (-reply->value<=best->value) return;
    *best=*reply;
    best->value=-reply->value;
    best->moves[ply]=m;
}

static Both resolve(Board *b,int ply,Stop *source) {
    ++tree_work;
    bool check=in_check(b,b->side);
    bool draw=check && is_repetition_or_fifty(b);
    HMove list[256];
    Stop stand;
    if (draw) stand=encode_stop(b,ply,4,0);
    else if (!check) stand=encode_stop(b,ply,0,0);
    else if (ply==DEEP_Q && movegen_legal(b,list)>0) stand=encode_stop(b,ply,2,material(b));
    else stand=encode_stop(b,ply,3,-SCORE_MATE+ply);
    if (source) *source=stand;
    Both best={.h={.value=stand.h,.leaf=stand},.s={.value=stand.s,.leaf=stand}};
    if (draw || ply==DEEP_Q) return best;
    int n=movegen_all(b,list);
    for (int i=0;i<n;i++) {
        HMove m=list[i];
        if (!check && (!MV_IS_TACTICAL(m) || (!MV_IS_PROMO(m) && losing_capture(b,m)))) continue;
        Undo u;
        if (!make_move(b,m,&u)) continue;
        Both child=resolve(b,ply+1,NULL);
        unmake_move(b,&u);
        improve_line(&best.h,&child.h,ply,m);
        improve_line(&best.s,&child.s,ply,m);
    }
    return best;
}

static void recover(Board *b,unsigned i,uint16_t *moves) {
    const Call *c=calls+i;
    assert(!c->auxiliary);
    if (c->parent) recover(b,c->parent,moves);
    if (c->parent && c->ply!=calls[c->parent].ply) {
        int matches=0;
        HMove legal[256],chosen=MV_NONE;
        int n=movegen_legal(b,legal);
        for (int k=0;k<n;k++) {
            Undo u;
            if (!make_move(b,legal[k],&u)) abort();
            if (key_of(b)==c->key) {
                ++matches;
                chosen=legal[k];
            }
            unmake_move(b,&u);
        }
        assert(matches==1 && c->ply>0 && c->ply<MAX_PLY);
        moves[c->ply-1]=chosen;
        Undo u;
        if (!make_move(b,chosen,&u)) abort();
    }
    assert(key_of(b)==c->key);
}

static void save_lesson(FILE *out,const Board *root,int id,int group,int seq,int side,unsigned i) {
    const Call *c=calls+i;
    Lesson z={.id=id,.cell=group,.draw=seq,.member=side,.node=i,.beta=c->b,.ply=c->ply,
              .observed=c->h,.live=c->v,.iteration=last.depth};
    Board b=*root;
    recover(&b,i,z.sequence);
    assert(z.sequence[0]==c->proposal && !in_check(&b,b.side));
    Both r=resolve(&b,0,&z.root);
    z.hl=r.h.leaf;
    z.sl=r.s.leaf;
    z.returned_h=r.h.value;
    z.returned_s=r.s.value;
    memcpy(z.hpath,r.h.moves,sizeof z.hpath);
    memcpy(z.spath,r.s.moves,sizeof z.spath);
    assert(orient(z.hl.h,z.hl.depth)==r.h.value && orient(z.sl.s,z.sl.depth)==r.s.value);
    if (fwrite(&z,sizeof z,1,out)!=1) abort();
}

typedef struct {unsigned a,b;} Two;
static bool duplicate(const Two selected[4][PER_CELL],unsigned a,unsigned b) {
    const uint64_t mask=UINT64_C(0x0000ffffffffffff);
    uint64_t x=calls[a].key&mask,y=calls[b].key&mask;
    for (int j=0;j<4;j++) for (int k=0;k<PER_CELL;k++) {
        Two p=selected[j][k];
        if (!p.a) break;
        uint64_t u=calls[p.a].key&mask,v=calls[p.b].key&mask;
        if ((x==u && y==v)||(x==v && y==u)) return true;
    }
    return false;
}

static unsigned select_pairs(const Board *b,Two selected[4][PER_CELL]) {
    unsigned kept[16384],n=0,ncase[4]={0},total=0;
    for (unsigned i=last.first+1;i<=last.end;i++) {
        const Call *c=calls+i;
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
            int g=2*((c->ply^d->ply)&1)+((c->h>=c->b)!=(d->h>=d->b));
            uint64_t seed=(uint64_t)(b->hash^2026122708u)<<32;
            unsigned at=ncase[g];
            if (at>=PER_CELL) {
                unsigned r=shuffle_key(seed+(uint64_t)g*100000000u+at);
                at=((uint64_t)r*(at+1))>>32;
                ++ncase[g];
                if (at>=PER_CELL) continue;
            }
            if (duplicate(selected,i,kept[k])) continue;
            if (ncase[g]<PER_CELL) {
                ++ncase[g];
                ++total;
            }
            selected[g][at]=(Two){kept[k],i};
        }
        kept[n++]=i;
    }
    return total;
}

static int lessons(const char *net,const char *file) {
    room=16385;
    calls=calloc(room,sizeof(Call));
    memo=calloc(MEMO_N,sizeof(*memo));
    if (!calls || !memo || !tt_init(1u<<20)) return 2;
    open_teacher(net);
    FILE *stream=fopen(file,"wb");
    if (!stream) return 2;
    char buf[8192];
    while (fgets(buf,sizeof buf,stdin)) {
        int id=atoi(buf);
        char *pos=strchr(buf,'\t');
        if (!pos || id<0 || id>=32768) return 2;
        Board b;
        load(&b,pos+1);
        last=(Attempt){0};
        tracking=1;
        Result h=cold(&b,16384);
        tracking=0;
        assert(same(h,cold(&b,16384)));
        Two selected[4][PER_CELL]={0};
        unsigned count=select_pairs(&b,selected);
        tree_work=static_work=0;
        for (int g=0;g<4;g++) for (int j=0;j<PER_CELL;j++) {
            Two p=selected[g][j];
            if (!p.a) break;
            save_lesson(stream,&b,id,g,j,0,p.a);
            save_lesson(stream,&b,id,g,j,1,p.b);
        }
        printf("[%d,%u,%u,%u,",id,count,tree_work,static_work);output(h);puts("]");
    }
    free(calls);free(memo);
    tt_free();
    return fclose(stream)||ferror(stdin)||ferror(stdout);
}
