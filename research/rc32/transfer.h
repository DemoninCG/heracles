/* Observers only. No alternative ever supplies a value to search(). */
#include "observe.h"
enum { ORIGINAL, CONSTANT, CONTEXT, PERMUTED, NMODELS };
#ifdef FIT_TRACE
#define MODELS 1
#define SAMPLE_BITS 10
static float evidence[10*16384][16];
#else
#ifdef SYNTHETIC
static unsigned char factor[NMODELS][16][6];
#else
#include "multipliers.h"
#endif
#define MODELS NMODELS
#define SAMPLE_BITS 7
#endif
typedef struct { int id[6],ref[MODELS]; } Snapshot;
static int16_t shadow[MODELS][10*16384];
static FILE *trace;
static int game_id;
static long long test_count, sample_count, potential, taught[MODELS], changes[MODELS];
static uint32_t seed=20261231;

static void check_tables(void) {
    /* Also compare the last writes in a game, including never-read cells. */
    for (int s=0;s<2;s++) {
        assert(!memcmp(shadow[0]+s*16384,ram_mem.corr_pawn[s],sizeof ram_mem.corr_pawn[s]));
        assert(!memcmp(shadow[0]+(2+s)*16384,ram_mem.corr_minor[s],sizeof ram_mem.corr_minor[s]));
        for (int j=0;j<2;j++)
            assert(!memcmp(shadow[0]+(4+2*j+s)*16384,ram_mem.corr_nonpawn[s][j],
                           sizeof ram_mem.corr_nonpawn[s][j]));
        assert(!memcmp(shadow[0]+(8+s)*16384,ram_mem.corr_cont[s],sizeof ram_mem.corr_cont[s]));
    }
}
static void reset_trace(void) {
    if (game_id) check_tables();
    ++game_id;
    memset(shadow,0,sizeof shadow);
#ifdef FIT_TRACE
    memset(evidence,0,sizeof evidence);
#endif
}
static int slot(const Board *b,int j) {
    return j==2 || j==3 ? j^b->side : j;
}
static int context(int depth,int error,int change,int tactical) {
    return 8*(depth>=3)+4*(abs(error)>=64)+2*tactical+(change*error>0);
}
static int updated(int old,int bonus,int factor) {
    return clamp(old+bonus*factor/8-((old*abs(bonus))>>10),-1024,1024);
}
static void capture_view(Snapshot *s,const Board *b,int ply,int raw,int original) {
    cells(b,ply,s->id);
    for (int p=0;p<MODELS;p++) {
        int sum=0;
        for (int j=0;j<6;j++) if (s->id[j]>=0) {
            int h=shadow[p][s->id[j]];
            if (!p) assert(h==observed_cell(b,j,s->id[j]));
            sum+=weight[j]*h;
        }
        s->ref[p]=abs(raw)>=SCORE_MATE_IN_MAX ? raw :
            clamp(raw+(sum>>8),1-SCORE_MATE_IN_MAX,SCORE_MATE_IN_MAX-1);
    }
    assert(s->ref[ORIGINAL]==original);
}
static void note_result(const Snapshot *s,const Board *b,int ply,int depth,int flag,
                        int raw,int best) {
    ++potential;
    int tactical=!!MV_IS_TACTICAL(path[ply-1].move);
    for (int p=0;p<MODELS;p++) {
        int err=best-s->ref[p];
        if (flag!=TT_EXACT && (flag==TT_LOWER ? err<=0 : err>=0)) continue;
        ++taught[p];
        int c=context(depth,err,s->ref[p]-raw,tactical);
        int q=clamp(err*(depth+1)/8,-256,256);
        int bonuses[6]={q,q*150/128,q*186/128,q*186/128,q*140/128,q*140/128};
        for (int j=0;j<6;j++) if (s->id[j]>=0) {
            int index=s->id[j],v=shadow[p][index],bonus=bonuses[j],m=8;
            if (!p) assert(v==observed_cell(b,j,index));
#ifdef FIT_TRACE
            float *e=evidence[index];
            for (int i=0;i<16;i++) e[i]*=1.0f-abs(bonus)/1024.0f;
            e[c]+=bonus;
#else
            m=factor[p][c][slot(b,j)];
            assert(0<=m && m<=16);
#endif
            int x=updated(v,bonus,m);
            if (!p) assert(x==gravity(v,bonus));
            if (x!=v) ++changes[p];
            shadow[p][index]=(int16_t)x;
        }
    }
}
static void sample_reader(const Board *b,int ply,int raw,int beta,int d,
                          int flag,int stored,const Snapshot *main) {
    int k=threshold(beta,d,path[ply-2].eval,flag,stored);
    if (abs(raw)>=SCORE_MATE_IN_MAX || k>raw+280 || k<=raw-280 ||
        k>=SCORE_MATE_IN_MAX || k<=1-SCORE_MATE_IN_MAX) return;
    ++test_count;
    seed^=seed<<13; seed^=seed>>17; seed^=seed<<5;
    if (seed>>(32-SAMPLE_BITS)) return;
    ++sample_count;
    Snapshot local;
    if (!main) {
        capture_view(&local,b,ply,raw,corrected(b,ply,raw));
        main=&local;
    }
    int old=main->ref[0];
    assert(old==raw+(observed_sum(b,main->id)>>8) ||
           abs(old)==SCORE_MATE_IN_MAX-1);
    int margin=d ? d*T_RFP-(old>path[ply-2].eval ? T_RFPI:0) : 0;
    assert((old>=k)==(old-margin>=beta));
    char fen[128]; board_to_fen(b,fen,sizeof fen);
    fprintf(trace,"%d\t%lld\t%d\t%d\t%d\t%d\t%d\t%s",game_id,test_count,d,beta,k,raw,old,fen);
#ifdef FIT_TRACE
    float f[96]={0};
    for (int j=0;j<6;j++) if (main->id[j]>=0) {
        float *e=evidence[main->id[j]];
        for (int i=0;i<16;i++) f[6*i+slot(b,j)]=weight[j]*e[i]/256.0f;
    }
    for (int i=0;i<96;i++) fprintf(trace,"\t%.8g",f[i]);
#else
    for (int p=1;p<MODELS;p++) fprintf(trace,"\t%d",main->ref[p]);
#endif
    fputc('\n',trace);
}
static void end_trace(void) {
    check_tables();
    assert(!fclose(trace));
    fprintf(stderr,"%d games, %lld eligible readers, %lld sampled, %lld potential writes\n",
            game_id,test_count,sample_count,potential);
    for (int i=0;i<MODELS;i++)
        fprintf(stderr,"model %d: %lld writes, %lld changed cells\n",i,taught[i],changes[i]);
}
