/* Independently choose the tactical line for every changed network. */
#include "policy.h"
#include "nnue.h"
#include "eval.c"
#include "records.h"
#define main integer_main
#include "integer.c"
#undef main

enum { MODELS=32 };
typedef struct {
    int value;
    uint16_t path[DEEP_Q];
} Line;
typedef struct { Line line[MODELS]; } Values;
typedef struct { int16_t bias[H],w[768][H]; } Layer;
static Layer layer[MODELS];
static uint64_t visits,statics,active[MODELS];
static int models;
static const uint8_t phase_head[]={0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7};

static void score(const uint8_t *pc,int side,int phase,int mat,int *scores,int count) {
    int head=phase_head[phase>24?24:phase];
    uint16_t features[2][32];
    int pieces=squares(pc,side,0,features[0]);
    int other=squares(pc,side,1,features[1]);
    assert(other==pieces);
    statics+=count;
    for (int k=0;k<models;k++) {
        int total=original.bias[head],live=0;
        for (int v=0;v<2;v++) {
            int16_t raw[H];
            memcpy(raw,layer[k].bias,sizeof raw);
            for (int j=0;j<pieces;j++) {
                const int16_t *f=layer[k].w[features[v][j]];
                for (int h=0;h<H;h++) raw[h]+=f[h];
            }
            for (int i=0;i<H;i++) {
                if (raw[i]<=0) continue;
                ++live;
                total+=original.output[2*head+v][i][clip(raw[i])];
            }
        }
        if (count) active[k]+=live;
        scores[k]=mat+(total>>4);
    }
}

static int known(Board *b,int *value) {
    int pawns=b->pwcount[0]+b->pwcount[1];
    Score special;
    if (pawns==1 && b->npcount[0]+b->npcount[1]==2) {
        *value=probe_kpk(b);
        return 1;
    }
    if (!pawns && b->phase<=6 && eval_pawnless_endgame(b,&special)) {
        *value=special;
        return 1;
    }
    return 0;
}

static Values search_game(Board *b,int ply,int *opening) {
    visits++;
    int check=in_check(b,b->side);
    int draw=check && is_repetition_or_fifty(b);
    int special=draw?0:-SCORE_MATE+ply;
    HMove moves[256];
    if (check && !draw && ply==DEEP_Q && movegen_legal(b,moves)>0) special=material(b);
    Values r;
    int values[MODELS];
    if (check || known(b,&special)) {
        for (int i=0;i<models;i++) values[i]=special;
    } else {
        uint8_t pc[64];
        for (int j=0;j<64;j++) pc[j]=b->sq[SQ88_TBL[j]];
        score(pc,b->side,b->phase,material(b),values,1);
    }
    for (int i=0;i<models;i++) {
        r.line[i]=(Line){.value=values[i]};
        if (opening) opening[i]=values[i];
    }
    if (draw || ply>=DEEP_Q) return r;
    int num=movegen_all(b,moves);
    for (int j=0;j<num;j++) {
        HMove m=moves[j];
        if (!check && (!MV_IS_TACTICAL(m) || (!MV_IS_PROMO(m) &&
            victim(b,m)<PC_TYPE(b->sq[MV_FROM88(m)]) && !see_ge(b,m,0)))) continue;
        Undo u;
        if (!make_move(b,m,&u)) continue;
        Values child=search_game(b,ply+1,NULL);
        unmake_move(b,&u);
        for (int k=0;k<models;k++) {
            if (-child.line[k].value<=r.line[k].value) continue;
            r.line[k]=child.line[k];
            r.line[k].value*=-1;
            r.line[k].path[ply]=m;
        }
    }
    return r;
}

static void start(Board *b,char *text,int expected) {
    text[strcspn(text,"\r\n")]=0;
    assert(atoi(text)==expected);
    char *moves=strchr(text,'\t');
    if (!moves) abort();
    board_set_startpos(b);
    for (char *s=strtok(moves+1," ");s;s=strtok(NULL," ")) {
        HMove m=move_from_str(b,s);
        Undo u;
        if (!m || !make_move(b,m,&u)) abort();
    }
}

int main(int argc,char **argv) {
    if (argc<4 || argc>3+MODELS) return 2;
    models=argc-3;
    input(argv[3],&original,sizeof original);
    for (int k=0;k<models;k++) {
        input(argv[3+k],&net,sizeof net);
        assert(!memcmp(&net,&original,offsetof(Net,b0)));
        memcpy(layer[k].bias,net.b0,sizeof net.b0);
        memcpy(layer[k].w,net.w,sizeof net.w);
    }
    board_init_tables();
    int external=!strcmp(argv[1],"positions");
    FILE *f=external?NULL:fopen(argv[1],"rb"),*out=fopen(argv[2],"wb");
    if ((!external && !f) || !out) return 2;
    char line[8192];
    Board root;
    int prev=-1;
    Lesson row;
    uint64_t records=0;
    if (external) {
        while (fgets(line,sizeof line,stdin)) {
            start(&root,line,++prev);
            int raw[MODELS];
            Values result=search_game(&root,0,raw);
            for (int i=0;i<models;i++) {
                int16_t v[]={raw[i],result.line[i].value,
                             memcmp(result.line[i].path,result.line[0].path,sizeof result.line[0].path)!=0};
                if (fwrite(v,sizeof v,1,out)!=1) return 2;
            }
            records++;
        }
    }
    while (!external && fread(&row,sizeof row,1,f)==1) {
        while (prev<row.id) {
            if (!fgets(line,sizeof line,stdin)) abort();
            start(&root,line,++prev);
        }
        Board b=root;
        for (int j=0;j<row.ply;j++) {
            Undo u;
            if (!make_move(&b,row.sequence[j],&u)) abort();
        }
        for (int j=0;j<64;j++) assert(b.sq[SQ88_TBL[j]]==row.root.pc[j]);
        assert(b.castle==row.root.rights && b.halfmove==row.root.clock && b.ep_sq==row.root.ep);
        int raw[MODELS],frozen[MODELS];
        Values values=search_game(&b,0,raw);
        if (!row.hl.kind) score(row.hl.pc,row.hl.side,row.hl.phase,row.hl.mat,frozen,0);
        else for (int i=0;i<models;i++) frozen[i]=row.hl.h;
        assert(raw[0]==row.root.h && values.line[0].value==row.returned_h && frozen[0]==row.hl.h);
        assert(!memcmp(row.hpath,values.line[0].path,sizeof row.hpath));
        for (int i=0;i<models;i++) {
            int same=!memcmp(row.hpath,values.line[i].path,sizeof row.hpath);
            int hold=(row.hl.depth&1)?-frozen[i]:frozen[i];
            assert(!same || hold==values.line[i].value);
            int16_t summary[]={raw[i],hold,values.line[i].value,!same};
            if (fwrite(summary,sizeof summary,1,out)!=1) return 2;
        }
        records++;
    }
    if ((!external && (ferror(f) || fclose(f))) || fclose(out)) return 2;
    printf("%llu %llu %llu",(unsigned long long)records,(unsigned long long)visits,
           (unsigned long long)statics);
    for (int i=0;i<models;i++) printf(" %llu",(unsigned long long)active[i]);
    puts("");
    return 0;
}
