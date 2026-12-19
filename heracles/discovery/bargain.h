/* D48 host observer, included AFTER the unmodified board.c.
 * Recompute attacks from file/rank distances (no DELTA_* or PC_ATK_BIT).
 * The driver only receives the production oracle's answer. */
#include <assert.h>
#include <stddef.h>

enum {
    QTT, QLIST, PARTITION, QUIET, DEFERRED, CASTLES, DOUBLES, MOVER_K,
    GOOD, IMMEDIATE, ENTER, NEED_LIST, SCANS, REPLIES, PAWNS, ABSENT,
    KINGS, ROYAL_HITS, RETRIES, STOP, LIMIT, REMOVED, AVOID, F_LIST, X_LIST,
    WITNESS, SHORTER, NONMIN, ANY_SAVED, MATERIAL_SAVED, N_STAT
};
static unsigned bargain[N_STAT];
static FILE *events;
static const int price[] = {0,100,320,330,500,950,20000};

static int attacks(const Board *b, int s, int t, int pt)
{
    int x=(t&7)-(s&7), y=(t>>4)-(s>>4);
    int a=abs(x), c=abs(y);
    if (s==t) return 0;
    if (pt==2) return a*c==2;
    if (pt==6) return a<=1 && c<=1;
    assert(pt>=3 && pt<=5);
    if (a==c ? pt==4 : ((a && c) || pt==3)) return 0;
    int step=(x>0)-(x<0)+16*((y>0)-(y<0));
    for (s+=step; s!=t; s+=step)
        if (b->sq[s]) return 0;
    return 1;
}

typedef struct {
    int sq,pt,checked,early;
} Scan;

static Scan ask(const Board *b, int to, int side, int bound, int any, int x)
{
    Scan a={SQ_NONE,7,0,0};
    for (int i=17; i>=15; i-=2) {
        int s=to+(side ? i : -i);
        if (!SQ_OFFBOARD(s) && b->sq[s]==1+8*side)
            return (Scan){s,1,0,0};
    }
    int n=b->npcount[side];
    assert(n>=1 && n<=16);
    for (int j=0; j<n; j++) {
        int s=b->nplist[side][j];
        assert(!SQ_OFFBOARD(s));
        int pc=b->sq[s], pt=pc&7;
        ++a.checked;
        if (!pc || pt>=a.pt) continue;
        assert(pc==pt+8*side && pt>=2 && pt<=6);
        if (!attacks(b,s,to,pt)) continue;
        a.sq=s;
        a.pt=pt;
        if (pt==2) break;
        if (x && (any || (pt<6 && price[pt]<=bound))) {
            a.early=1;
            break;
        }
    }
    return a;
}

/* Clear for continuation only; even a king on the last possible
 * removal has a continuation. Independent of the stock save arrays. */
static int trial(Board *b, HMove m, int margin, int x, Scan *path)
{
    int s=MV_FROM88(m), t=MV_TO88(m), res=1, side=!b->side;
    int swap=price[b->sq[s]&7]+margin-price[b->sq[t]&7];
    if (MV_FLAGS(m)&MF_CASTLE_K || swap<=0) {
        if (!x) ++bargain[IMMEDIATE];
        return 1;
    }
    if (!x) ++bargain[ENTER];
    int king=0, n=0, list=0;
    uint16_t undo[18];
    for (;;) {
        assert(n<18 && b->sq[s] && s!=t && swap>=0 && swap<=20000);
        undo[n++]=(s<<8)|b->sq[s];
        b->sq[s]=0;
        uint8_t pt=7;
        int exact=find_lva(b->sq,b,t,side,&pt);
        Scan a=ask(b,t,side,swap-res,king,x);
        if (!a.early) {
            assert(a.sq==exact && a.pt==pt);
        } else {
            assert(x && exact!=SQ_NONE && pt<=a.pt);
            assert(king || (pt<6 && price[pt]-swap < !res));
        }
        if (!x) {
            path[n-1]=a;
            ++bargain[SCANS];
            bargain[F_LIST]+=a.checked;
            list|=(a.checked!=0);
            bargain[PAWNS]+=(a.pt==1);
            bargain[ABSENT]+=(exact==SQ_NONE);
            bargain[REPLIES]+=king;
        } else {
            Scan f=path[n-1];
            assert(f.sq==exact && f.pt==pt && f.checked>=a.checked);
            bargain[X_LIST]+=a.checked;
            int saved=f.checked-a.checked;
            if (saved) {
                assert(a.early);
                bargain[king ? ANY_SAVED : MATERIAL_SAVED]+=saved;
                if (!king) ++bargain[SHORTER];
            }
            if (a.early && !king) {
                ++bargain[WITNESS];
                bargain[NONMIN]+=(pt<a.pt);
            }
        }
        if (a.sq==SQ_NONE) break;
        res=!res;
        if (king) {
            if (!x) ++bargain[ROYAL_HITS];
            break;
        }
        if (!x) ++bargain[REMOVED]; /* includes stock's last normal clear */
        if (a.early) break;
        king=(a.pt==6);
        if (king) {
            if (!x) ++bargain[KINGS];
        } else {
            swap=price[a.pt]-swap;
            if (swap<res || n==17) {
                if (!x) {
                    ++bargain[swap<res ? STOP : LIMIT];
                    ++bargain[AVOID];
                }
                break;
            }
            if (!x) ++bargain[RETRIES];
        }
        side=!side;
        s=a.sq;
    }
    if (!x) bargain[NEED_LIST]+=list;
    while (n) {
        uint16_t entry=undo[--n];
        assert(!b->sq[entry>>8]);
        b->sq[entry>>8]=(uint8_t)entry;
    }
    return res;
}

static int exchange(Board *b, HMove m, int margin, int site)
{
    unsigned f=MV_FLAGS(m), from=MV_FROM88(m), to=MV_TO88(m);
    int a=b->sq[from], v=b->sq[to];
    assert(a && a<15 && v<15 && PC_COLOR(a)==b->side && from!=to);
    assert(!MV_IS_PROMO(m) && f!=MF_EP);
    if (site==QUIET) {
        assert(f==MF_QUIET || f==MF_DBL_PAWN || f==MF_CASTLE_K || f==MF_CASTLE_Q);
        assert(!v && margin>=-200 && margin<=-50 && margin%50==0);
    } else {
        assert(f==MF_CAPTURE && v && PC_COLOR(v)!=b->side && PC_TYPE(v)<PC_TYPE(a));
        assert(site==DEFERRED ? margin>=-320 && margin<=-80 && margin%80==0 : !margin);
    }
    ++bargain[site];
    bargain[CASTLES]+=(f==MF_CASTLE_K || f==MF_CASTLE_Q);
    bargain[DOUBLES]+=(f==MF_DBL_PAWN);
    bargain[MOVER_K]+=(PC_TYPE(a)==6);
    Board backup;
    Scan path[18];
    memcpy(&backup,b,sizeof backup);
    int answer=see_ge(b,m,margin);
    assert(!memcmp(&backup,b,sizeof backup));
    for (int i=0; i<2; i++) {
        int r=trial(b,m,margin,i,path);
        assert(answer==r && !memcmp(&backup,b,sizeof backup));
    }
    bargain[GOOD]+=answer;
    uint16_t record[6]={b->hash,b->hash>>16,b->hash_hi,m,margin,2*site+answer};
    assert(fwrite(record,sizeof record,1,events)==1);
    return answer;
}

static void bargain_report(void)
{
    for (int i=0;i<N_STAT;++i)
        fprintf(stderr,"%u%c",bargain[i],i==N_STAT-1 ? '\n':' ');
    memset(bargain,0,sizeof bargain);
}
