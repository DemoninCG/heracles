/* Private host model of the RC32+E representation. Word cells, wide sums.
 * The search's side and ply can change on a null move without a key push. */
#include <assert.h>
typedef struct { uint16_t k[4]; } Keys;
enum { PAWN_KEY, MINOR_KEY, WHITE_KEY, BLACK_KEY };
static Keys key_stack[MAX_PLY + 4], *keys;
static uint16_t prev2[1024], cur2[1024];
static int16_t cor[10 * 16384], cont[3][32768];
static const int weight[6] = {15,11,13,13,9,9};
static const int inverse[6] = {-4369,-29789,20165,20165,-29127,-29127};
static uint16_t folded(uint32_t h) { return (h ^ (h >> 14)) & 16383u; }
static uint16_t offset2(uint32_t h) { return (uint16_t)((h ^ (h >> 15)) << 1); }

static void xor_piece(Keys *to, int pc, int sq) {
    uint16_t x = folded(PCSQ_TBL[pc][sq].zob);
    int pt = PC_TYPE(pc);
    if (pt == PT_PAWN) to->k[PAWN_KEY] ^= x;
    else {
        to->k[WHITE_KEY + PC_COLOR(pc)] ^= x;
        if (pt == PT_KNIGHT || pt == PT_BISHOP || pt == PT_KING)
            to->k[MINOR_KEY] ^= x;
    }
}
static void check_keys(const Board *b) {
    for (int j=0; j<4; ++j) assert(keys->k[j] == ram_hash_key(b, j));
}
static void root_keys(const Board *b) {
    keys = key_stack;
    for (int i=0; i<4; ++i) keys->k[i] = ram_hash_key(b,i);
}
static int rc_make(Board *b, HMove m, Undo *u) {
    int f = MV_FROM88(m), t = MV_TO88(m), pc = b->sq[f];
    if (!make_move(b,m,u)) return 0;
    assert(keys < key_stack + MAX_PLY + 3);
    keys[1] = keys[0]; ++keys;
    xor_piece(keys,pc,f);
    xor_piece(keys,b->sq[t],t);
    if (u->captured) xor_piece(keys,u->captured,u->cap_sq);
    if (MV_FLAGS(m) == MF_CASTLE_Q || MV_FLAGS(m) == MF_CASTLE_K) {
        int rook = MAKE_PC(PC_COLOR(pc), PT_ROOK);
        xor_piece(keys,rook,t>f ? t+1 : t-2);
        xor_piece(keys,rook,t>f ? t-1 : t+1);
    }
#ifdef CHECK_KEYS
    check_keys(b);
#endif
    return 1;
}
static void rc_unmake(Board *b, Undo *u) {
    assert(keys > key_stack); --keys;
    unmake_move(b,u);
#ifdef CHECK_KEYS
    check_keys(b);
#endif
}

static inline unsigned cont_id(int a, int b) {
    /* Signed offset relative to the middle entry of a 32K table. */
    int16_t displ = (int16_t)(prev2[a] ^ cur2[b]);
    return (unsigned)(16384 + displ / 2);
}
static inline int16_t *ram_cont(const Board *b, int ply, HMove m, int slot) {
    int a = path[ply-(1 << slot)].destination;
    int cur = b->sq[MV_FROM88(m)]*64 + MV_TO64(m);
    return a ? &cont[slot][cont_id(a,cur)] : NULL;
}
static void clear_compact(void) {
    for (unsigned i=0; i<1024; i++) {
        prev2[i] = offset2(i*2654435761u) ^ 32768u;
        cur2[i] = offset2(i*40503u);
    }
    memset(cont,0,sizeof cont);
    memset(cor,0,sizeof cor);
}
static inline int divide5(int h, int c4) {
    int d = c4 + ((-c4) >> 2);
    uint16_t r = (uint16_t)(h + d);
    int neg = ((r >> 15) ^ ((((h ^ r) & (d ^ r)) >> 15) & 1));
    uint16_t a = neg ? (uint16_t)-r : r;
    int q = ((uint32_t)a * 52429u) >> 18;
    return neg ? -q : q;
}
static inline int quiet_score(const Board *b, HMove m, int ply, int value) {
    int c4=0;
    for (int slot=0; slot<3; ++slot) {
        int16_t *c=ram_cont(b,ply,m,slot);
        if (c) {
            if (slot==2) c4=*c;
            else value+=*c;
        }
    }
    return divide5(value,c4);
}
static inline void cells(const Board *b, int ply, int *id) {
    int s = b->side, last = path[ply-1].destination;
    int p2 = path[ply-2].destination, p4 = path[ply-4].destination;
    for (int j=0; j<4; ++j) id[j] = ((j*2+s)<<14) + keys->k[j];
    id[4] = last && p2 ? (8<<14) + (((p2<<4)^last)&16383) : -1;
    id[5] = last && p4 ? (9<<14) + (((p4<<4)^last)&16383) : -1;
}
static int raw_cell(int stored, int j) {
    return (int16_t)(stored*inverse[j]);
}
static inline int gravity(int old, int bonus) {
    return clamp(old+bonus-((old*abs(bonus))>>10),-1024,1024);
}
static inline int add_corr(int raw, int total) {
    return clamp(raw+(total>>8),1-SCORE_MATE_IN_MAX,SCORE_MATE_IN_MAX-1);
}
int corrected(const Board *b, int ply, int raw) {
    if (abs(raw) >= SCORE_MATE_IN_MAX) return raw;
    int id[6], total=0;
    cells(b,ply,id);
    for (int j=0; j<6; ++j) if (id[j]>=0) total += cor[id[j]];
    return add_corr(raw,total);
}
#ifdef TEST_INTERVAL
#include "../route.h"
#endif
void learn_error(const Board *b, int ply, int depth, int error) {
    int q = clamp(error*(depth+1)/8,-256,256);
    int id[6], bonus[6]={q,q*150/128,q*186/128,q*186/128,q*140/128,q*140/128};
    cells(b,ply,id);
    for (int j=0; j<6; ++j) if (id[j]>=0) {
        int old = raw_cell(cor[id[j]],j);
        int val = gravity(old,bonus[j]);
        cor[id[j]] = (int16_t)(val*weight[j]);
        record_update(val);
    }
}
