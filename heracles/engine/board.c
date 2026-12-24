#include "board.h"
#include "tune.h"
#include "eval.h"
#include "movegen.h"
#include "nnue.h"
#include <stddef.h>
#include <string.h>

const uint8_t SQ88_TBL[64] = {
    0x00,0x01,0x02,0x03,0x04,0x05,0x06,0x07,
    0x10,0x11,0x12,0x13,0x14,0x15,0x16,0x17,
    0x20,0x21,0x22,0x23,0x24,0x25,0x26,0x27,
    0x30,0x31,0x32,0x33,0x34,0x35,0x36,0x37,
    0x40,0x41,0x42,0x43,0x44,0x45,0x46,0x47,
    0x50,0x51,0x52,0x53,0x54,0x55,0x56,0x57,
    0x60,0x61,0x62,0x63,0x64,0x65,0x66,0x67,
    0x70,0x71,0x72,0x73,0x74,0x75,0x76,0x77
};

const uint8_t SQ64_TBL[128] = {
     0, 1, 2, 3, 4, 5, 6, 7,  0,0,0,0,0,0,0,0,
     8, 9,10,11,12,13,14,15,  0,0,0,0,0,0,0,0,
    16,17,18,19,20,21,22,23,  0,0,0,0,0,0,0,0,
    24,25,26,27,28,29,30,31,  0,0,0,0,0,0,0,0,
    32,33,34,35,36,37,38,39,  0,0,0,0,0,0,0,0,
    40,41,42,43,44,45,46,47,  0,0,0,0,0,0,0,0,
    48,49,50,51,52,53,54,55,  0,0,0,0,0,0,0,0,
    56,57,58,59,60,61,62,63,  0,0,0,0,0,0,0,0
};

const uint8_t PHASE_WT[8] = { 0, 0, 1, 1, 2, 4, 0, 0 };

/* Linear material skip base (exact 1.57x export of MAT_BASE = {60, 215, 225, 330, 625}) */
const int16_t MAT_SKIP_PC[16] = {
       0,   T_MP,  T_MN,  T_MB,  T_MR,  T_MQ,    0, 0,
       0,  -T_MP, -T_MN, -T_MB, -T_MR, -T_MQ,    0, 0
};

const uint8_t PC_ATK_BIT[16] = {
    0, ATK_WP, ATK_N, ATK_B, ATK_R, ATK_Q, ATK_K, 0,
    0, ATK_BP, ATK_N, ATK_B, ATK_R, ATK_Q, ATK_K, 0
};

uint8_t CASTLE_MASK[128];

uint8_t DELTA_ATK[256];
int8_t  DELTA_STEP[256];

PcSqEntry PCSQ_TBL[16][128];
PcSqEntry *PCSQ_ROW[16];

uint32_t ZOB_SIDE;
uint16_t ZOB_SIDE_HI;
uint32_t ZOB_CASTLE[16];
uint16_t ZOB_CASTLE_HI[16];
uint32_t ZOB_EP[8];
uint16_t ZOB_EP_HI[8];

uint16_t SQ64_HI_OFF[128];
uint8_t  SQ64_LO_OFF[128];

static uint32_t rng_s = 0x5EED1987u;
static uint32_t rng32(void)
{
    uint32_t x = rng_s;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    rng_s = x;
    return x;
}

uint16_t ch_prefix[1024];
static int tables_ready = 0;
#ifdef __m68k__
/* Tactical score in the high word and byte offset in cap_hist (before
 * adding the destination square) in the low word. Index by both full
 * piece codes: an empty destination on a capture means en passant. */
uint32_t n1_pair[16*16];
#endif

#ifdef __m68k__
#pragma GCC push_options
#pragma GCC optimize ("Os")
#endif
void board_init_tables(void)
{
    int i, pc, s;
    if (tables_ready) return;
    tables_ready = 1;
    /* Permute the previous-move XOR contribution once at startup. Bit 10 is
     * the one a destination to88 << 7 leaves clear. */
    for (i = 0; i < 1024; ++i)
        ch_prefix[i] = ((i & 1) << 13) | ((i & 254) >> 1) | ((i & 256) << 2) | ((i & 512) << 5);

#ifdef __m68k__
    for (i = 0; i < 16*16; i++) {
        int a = i >> 4, v = i & 7;
        if (!v) v = PT_PAWN;
        n1_pair[i] = ((uint32_t)(256*v-8*(a&7)) << 16) | (1024*a+2*v);
    }
#endif
    for (i = 0; i < 128; i++) {
        uint8_t s64 = (i & 0x88) ? 0u : SQ64_TBL[i];
        CASTLE_MASK[i] = 15;
        SQ64_HI_OFF[i] = (uint16_t)((uint16_t)s64 << 7);
        SQ64_LO_OFF[i] = (uint8_t)(s64 << 1);
    }
    CASTLE_MASK[SQ_A1] &= (uint8_t)~CASTLE_WQ;
    CASTLE_MASK[SQ_E1] &= (uint8_t)~(CASTLE_WK | CASTLE_WQ);
    CASTLE_MASK[SQ_H1] &= (uint8_t)~CASTLE_WK;
    CASTLE_MASK[SQ_A8] &= (uint8_t)~CASTLE_BQ;
    CASTLE_MASK[SQ_E8] &= (uint8_t)~(CASTLE_BK | CASTLE_BQ);
    CASTLE_MASK[SQ_H8] &= (uint8_t)~CASTLE_BK;

    memset(DELTA_ATK, 0, sizeof(DELTA_ATK));
    memset(DELTA_STEP, 0, sizeof(DELTA_STEP));

    /* Pawn attacks (dst - src) */
    DELTA_ATK[128 + 15] |= ATK_WP;
    DELTA_ATK[128 + 17] |= ATK_WP;
    DELTA_ATK[128 - 15] |= ATK_BP;
    DELTA_ATK[128 - 17] |= ATK_BP;

    /* Knight jumps */
    {
        static const int8_t nd[8] = { -33, -31, -18, -14, 14, 18, 31, 33 };
        for (i = 0; i < 8; i++) DELTA_ATK[128 + nd[i]] |= ATK_N;
    }

    /* King steps */
    {
        static const int8_t kd[8] = { -17, -16, -15, -1, 1, 15, 16, 17 };
        for (i = 0; i < 8; i++) DELTA_ATK[128 + kd[i]] |= ATK_K;
    }

    /* Diagonal rays (B, Q) */
    {
        static const int8_t bd[4] = { -17, -15, 15, 17 };
        for (i = 0; i < 4; i++) {
            int k;
            for (k = 1; k <= 7; k++) {
                int idx = 128 + k * bd[i];
                DELTA_ATK[idx] |= (ATK_B | ATK_Q);
                DELTA_STEP[idx] = bd[i];
            }
        }
    }

    /* Orthogonal rays (R, Q) */
    {
        static const int8_t rd[4] = { -16, -1, 1, 16 };
        for (i = 0; i < 4; i++) {
            int k;
            for (k = 1; k <= 7; k++) {
                int idx = 128 + k * rd[i];
                DELTA_ATK[idx] |= (ATK_R | ATK_Q);
                DELTA_STEP[idx] = rd[i];
            }
        }
    }

    rng_s = 0x5EED1987u;
    memset(PCSQ_TBL, 0, sizeof(PCSQ_TBL));
#ifdef C3
    /* Use the otherwise empty pad of the offboard twin. The real square's
     * pad is live (list indexing). Preserve SB_PZ's order, including holes. */
    {
        uint32_t x = 0x9E3779B9u;
        for (int c=0; c<2; ++c)
            for (int sq=0; sq<128; ++sq) {
                x ^= x << 13; x ^= x >> 17; x ^= x << 5;
                if (!SQ_OFFBOARD(sq))
                    PCSQ_TBL[MAKE_PC(c,PT_PAWN)][sq+8].pad = (x & 16383u) << 1;
            }
    }
    _Static_assert(offsetof(NnueAcc, pawn_key) == sizeof(NnueAcc)-2 &&
                   sizeof(PcSqEntry) == 8 && offsetof(PcSqEntry, pad) == 6, "C3 layout");
#endif
    for (pc = 0; pc < 16; pc++) {
        PCSQ_ROW[pc] = PCSQ_TBL[pc];
        for (s = 0; s < 64; s++) {
            uint8_t sq88 = SQ88_TBL[s];
            PCSQ_TBL[pc][sq88].zob    = rng32();
            PCSQ_TBL[pc][sq88].zob_hi = (uint16_t)(rng32() & 0xFFFFu);
            PCSQ_TBL[pc][sq88].pad    = 0;
        }
    }
    ZOB_SIDE    = rng32();
    ZOB_SIDE_HI = (uint16_t)(rng32() & 0xFFFFu);
    for (i = 0; i < 16; i++) {
        ZOB_CASTLE[i]    = rng32();
        ZOB_CASTLE_HI[i] = (uint16_t)(rng32() & 0xFFFFu);
    }
    for (i = 0; i < 8; i++) {
        ZOB_EP[i]    = rng32();
        ZOB_EP_HI[i] = (uint16_t)(rng32() & 0xFFFFu);
    }

#ifdef __m68k__
    /* Each valid 0x88 origin has an unused twin eight entries later.
     * Fold the turn change into removal; bias the destination list index
     * relative to nplist + 32 (negative for non-pawns). */
    _Static_assert(sizeof(PcSqEntry)==8 && offsetof(PcSqEntry,pad)==6 &&
        offsetof(Board,nplist)==256 && offsetof(Board,pwlist)==290, "move layout");
    for (pc=0; pc<16; ++pc) {
        for (s=0; s<64; ++s) {
            PcSqEntry *e = &PCSQ_TBL[pc][SQ88_TBL[s]];
            e[8].zob = e->zob ^ ZOB_SIDE;
            e[8].zob_hi = e->zob_hi ^ ZOB_SIDE_HI;
            if (PC_TYPE(pc) != PT_PAWN) e[8].pad = pc*64 + s;   /* PlyRec.dest */
            e->pad = (uint16_t)(PC_TYPE(pc)==PT_PAWN ?
                       (PC_COLOR(pc) ? 10 : 2) : (PC_COLOR(pc) ? -16 : -32));
        }
    }
#endif
    eval_init_tables();
}

void board_clear(Board *b)
{
    int i;
    memset(b, 0, sizeof(*b));
    memset(b->sq_pad_lo, PC_OFFBOARD, 256);
    for (i = 0; i < 64; i++) {
        b->sq[SQ88_TBL[i]] = PC_EMPTY;
    }
    b->ep_sq = SQ_NONE;
    b->acc = NULL;
}

static void add_piece(Board *b, uint8_t pc, uint8_t sq88)
{
    uint8_t c   = PC_COLOR(pc);
    uint8_t pt  = PC_TYPE(pc);
    const PcSqEntry *e = &PCSQ_TBL[pc][sq88];

    b->sq[sq88] = pc;
    if (pt == PT_PAWN) {
        uint8_t slot = b->pwcount[c]++;
        b->pwlist[c][slot] = sq88;
        b->pidx[sq88] = slot;
    } else if (pt == PT_KING) {
        if (b->npcount[c] == 0) {
            b->nplist[c][0] = sq88;
            b->pidx[sq88] = 0;
            b->npcount[c] = 1;
        } else {
            uint8_t moved_sq = b->nplist[c][0];
            uint8_t slot = b->npcount[c]++;
            b->nplist[c][slot] = moved_sq;
            b->pidx[moved_sq] = slot;
            b->nplist[c][0] = sq88;
            b->pidx[sq88] = 0;
        }
    } else {
        uint8_t slot = b->npcount[c]++;
        b->nplist[c][slot] = sq88;
        b->pidx[sq88] = slot;
    }

    b->hash    ^= e->zob;
    b->hash_hi ^= e->zob_hi;
    b->phase   += (int8_t)PHASE_WT[pt];
    b->mat      = (int16_t)(b->mat + MAT_SKIP_PC[pc]);
}

int board_set_fen(Board *b, const char *fen)
{
    int rank = 7, file = 0;
    const char *p = fen;
    board_init_tables();
    board_clear(b);

    while (*p && *p != ' ') {
        char ch = *p++;
        if (ch == '/') {
            rank--;
            file = 0;
        } else if (ch >= '1' && ch <= '8') {
            file += (ch - '0');
        } else {
            uint8_t pc = PC_EMPTY;
            switch (ch) {
            case 'P': pc = WP; break; case 'N': pc = WN; break;
            case 'B': pc = WB; break; case 'R': pc = WR; break;
            case 'Q': pc = WQ; break; case 'K': pc = WK; break;
            case 'p': pc = BP; break; case 'n': pc = BN; break;
            case 'b': pc = BB; break; case 'r': pc = BR; break;
            case 'q': pc = BQ; break; case 'k': pc = BK; break;
            default: return 0;
            }
            if (rank < 0 || file > 7) return 0;
            add_piece(b, pc, MAKE_SQ(file, rank));
            file++;
        }
    }
    if (*p == ' ') p++;
    b->side = (*p == 'b') ? BLACK : WHITE;
    if (b->side == BLACK) {
        b->hash    ^= ZOB_SIDE;
        b->hash_hi ^= ZOB_SIDE_HI;
    }
    while (*p && *p != ' ') p++;
    if (*p == ' ') p++;

    while (*p && *p != ' ') {
        switch (*p++) {
        case 'K': b->castle |= CASTLE_WK; break;
        case 'Q': b->castle |= CASTLE_WQ; break;
        case 'k': b->castle |= CASTLE_BK; break;
        case 'q': b->castle |= CASTLE_BQ; break;
        default: break;
        }
    }
    b->hash    ^= ZOB_CASTLE[b->castle];
    b->hash_hi ^= ZOB_CASTLE_HI[b->castle];

    if (*p == ' ') p++;
    if (*p >= 'a' && *p <= 'h' && p[1] >= '1' && p[1] <= '8') {
        uint8_t f = (uint8_t)(p[0] - 'a');
        uint8_t r = (uint8_t)(p[1] - '1');
        uint8_t ep = MAKE_SQ(f, r);
        uint8_t pawn_sq = (b->side == WHITE) ? (uint8_t)(ep - 16u) : (uint8_t)(ep + 16u);
        uint8_t ep_cap = MAKE_PC(b->side, PT_PAWN);
        if ((!SQ_OFFBOARD((uint8_t)(pawn_sq - 1u)) && b->sq[pawn_sq - 1u] == ep_cap) ||
            (!SQ_OFFBOARD((uint8_t)(pawn_sq + 1u)) && b->sq[pawn_sq + 1u] == ep_cap)) {
            b->ep_sq = ep;
            b->hash    ^= ZOB_EP[f];
            b->hash_hi ^= ZOB_EP_HI[f];
        } else {
            b->ep_sq = SQ_NONE;
        }
        p += 2;
    } else {
        b->ep_sq = SQ_NONE;
        while (*p && *p != ' ') p++;
    }

    if (*p == ' ') p++;
    {
        unsigned hm = 0;
        while (*p >= '0' && *p <= '9') hm = hm * 10u + (unsigned)(*p++ - '0');
        b->halfmove = (uint8_t)(hm > 200 ? 200 : hm);
    }

    b->ply = 0;
    b->hist_hash[0]    = b->hash;
    b->hist_hash_hi[0] = b->hash_hi;
    return 1;
}

void board_set_startpos(Board *b)
{
    board_set_fen(b, "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
}

void board_to_fen(const Board *b, char *buf, size_t buflen)
{
    static const char PCHR[17] = ".PNBRQK..pnbrqk.";
    char *o = buf;
    char *end = buf + buflen - 1;
    int r, f;
    for (r = 7; r >= 0 && o < end; r--) {
        int emp = 0;
        for (f = 0; f < 8; f++) {
            uint8_t pc = b->sq[MAKE_SQ(f, r)];
            if (pc == PC_EMPTY) {
                emp++;
            } else {
                if (emp && o < end) { *o++ = (char)('0' + emp); emp = 0; }
                if (o < end) *o++ = PCHR[pc];
            }
        }
        if (emp && o < end) *o++ = (char)('0' + emp);
        if (r > 0 && o < end) *o++ = '/';
    }
    if (o + 4 < end) {
        *o++ = ' ';
        *o++ = (b->side == WHITE) ? 'w' : 'b';
        *o++ = ' ';
    }
    if (b->castle == 0) {
        if (o < end) *o++ = '-';
    } else {
        if ((b->castle & CASTLE_WK) && o < end) *o++ = 'K';
        if ((b->castle & CASTLE_WQ) && o < end) *o++ = 'Q';
        if ((b->castle & CASTLE_BK) && o < end) *o++ = 'k';
        if ((b->castle & CASTLE_BQ) && o < end) *o++ = 'q';
    }
    if (o + 4 < end) {
        *o++ = ' ';
        if (b->ep_sq == SQ_NONE) {
            *o++ = '-';
        } else {
            *o++ = (char)('a' + SQ_FILE(b->ep_sq));
            *o++ = (char)('1' + SQ_RANK(b->ep_sq));
        }
        *o++ = ' ';
        *o++ = '0';
        *o++ = ' ';
        *o++ = '1';
    }
    *o = '\0';
}


#ifdef __m68k__
#pragma GCC pop_options
#endif
/* Compile-time verification of struct Board offsets used by m68k_hot.S */
typedef char _chk_off_sq[(offsetof(Board, sq) == 64) ? 1 : -1];
typedef char _chk_off_nplist[(offsetof(Board, nplist) == 256) ? 1 : -1];
typedef char _chk_off_npcount[(offsetof(Board, npcount) == 288) ? 1 : -1];
typedef char _chk_off_pwlist[(offsetof(Board, pwlist) == 290) ? 1 : -1];
typedef char _chk_off_pwcount[(offsetof(Board, pwcount) == 306) ? 1 : -1];
typedef char _chk_off_side[(offsetof(Board, side) == 436) ? 1 : -1];
typedef char _chk_off_ep[(offsetof(Board, ep_sq) == 438) ? 1 : -1];

#ifndef __m68k__
/* 68000-tuned 0x88 attack check: scans ONLY non-pawns (nplist) with offset pointer! */
int is_square_attacked(const Board *b, int sq, int by_side)
{
    const uint8_t *sq_arr = b->sq;
    const uint8_t *np = b->nplist[by_side];
    int16_t cnt = (int16_t)b->npcount[by_side];
    const uint8_t *atk_row = DELTA_ATK + 128 - (int16_t)sq;
    int16_t sq16 = (int16_t)sq;

    /* 1. Direct pawn check (2 byte loads, 0x80 offboard sentinel avoids SQ_OFFBOARD!) */
    if (by_side == WHITE) {
        if (sq_arr[sq16 - 17] == WP || sq_arr[sq16 - 15] == WP) return 1;
    } else {
        if (sq_arr[sq16 + 17] == BP || sq_arr[sq16 + 15] == BP) return 1;
    }

    /* 2. Non-pawn loop: check DELTA_ATK BEFORE reading board[psq]!
     * Non-pawn attacks (N, B, R, Q, K) are symmetric so atk_row[psq] == DELTA_ATK[128 + psq - sq]. */
    while (--cnt >= 0) {
        int16_t psq = (int16_t)(*np++);
        uint8_t mask = atk_row[psq];
        if (mask) {
            uint8_t pc = sq_arr[psq];
            if (mask & PC_ATK_BIT[pc]) {
                uint8_t pt = PC_TYPE(pc);
                if (!IS_SLIDER(pt)) return 1;
                {
                    int8_t step = DELTA_STEP[128 + sq16 - psq];
                    int16_t cur = (int16_t)(psq + step);
                    while (cur != sq16) {
                        if (sq_arr[cur] != PC_EMPTY) goto blocked;
                        cur = (int16_t)(cur + step);
                    }
                    return 1;
                }
            }
        }
    blocked: ;
    }
    return 0;
}
#endif

int in_check(const Board *b, uint8_t side)
{
    return is_square_attacked(b, (int)b->nplist[side][0], (int)(side ^ 1u));
}

/* Fast 68000-friendly Static Exchange Evaluation (see_ge) using 0x88 + piece lists. */
#ifdef __m68k__
_Static_assert(offsetof(Board,sq)==64 && offsetof(Board,nplist)==256 &&
    offsetof(Board,npcount)==288 && offsetof(Board,side)==436 &&
    ATK_N==4 && ATK_B==8 && ATK_R==16 && ATK_Q==32 && ATK_K==64, "SEE layout");
#else
static const int16_t SEE_VAL[8] = { 0, 100, 320, 330, 500, 950, 20000, 0 };

uint8_t find_lva(const uint8_t *occ, const Board *b, int sq, int side, uint8_t *out_pt)
{
    int16_t sq16 = (int16_t)sq;
    const uint8_t *atk_row = DELTA_ATK + 128 - sq16;
    uint8_t best_sq = SQ_NONE;
    uint8_t best_pt = 7;

    /* 1. Pawn attackers (cheapest -> immediate return! 0x80 sentinel avoids SQ_OFFBOARD) */
    if (side == WHITE) {
        if (occ[sq16 - 17] == WP) { *out_pt = PT_PAWN; return (uint8_t)(sq16 - 17); }
        if (occ[sq16 - 15] == WP) { *out_pt = PT_PAWN; return (uint8_t)(sq16 - 15); }
    } else {
        if (occ[sq16 + 17] == BP) { *out_pt = PT_PAWN; return (uint8_t)(sq16 + 17); }
        if (occ[sq16 + 15] == BP) { *out_pt = PT_PAWN; return (uint8_t)(sq16 + 15); }
    }

    /* 2. Non-pawns: scan nplist[side], pick smallest piece type */
    {
        const uint8_t *np = b->nplist[side];
        int16_t cnt = (int16_t)b->npcount[side];
        while (--cnt >= 0) {
            int16_t psq = (int16_t)(*np++);
            uint8_t mask = atk_row[psq];
            if (mask) {
                uint8_t pc = occ[psq];
                if (pc != PC_EMPTY && (mask & PC_ATK_BIT[pc])) {
                    uint8_t pt = PC_TYPE(pc);
                    if (pt < best_pt) {
                        if (IS_SLIDER(pt)) {
                            int8_t step = DELTA_STEP[128 + sq16 - psq];
                            int16_t cur = (int16_t)(psq + step);
                            while (cur != sq16) {
                                if (occ[cur] != PC_EMPTY) goto see_blocked;
                                cur = (int16_t)(cur + step);
                            }
                        }
                        best_pt = pt;
                        best_sq = (uint8_t)psq;
                        if (best_pt == PT_KNIGHT) break; /* Can't beat Knight now that pawns checked */
                    }
                }
            }
        see_blocked: ;
        }
    }

    *out_pt = best_pt;
    return best_sq;
}

int see_ge(const Board *b, HMove m, int16_t threshold)
{
    uint8_t from, to, att_pt, vic_pt;
    uint16_t fl;
    int16_t swap;
    uint8_t *occ = (uint8_t *)b->sq; /* temporarily mutated and cleanly restored! */
    uint8_t saved_sq[20];
    uint8_t saved_pc[20];
    int16_t n_saved = 0;
    uint8_t side;
    int16_t res = 1;

    fl = MV_FLAGS(m);
    if (fl == MF_CASTLE_K || fl == MF_CASTLE_Q) return (0 >= threshold);

    from   = MV_FROM88(m);
    to     = MV_TO88(m);
    att_pt = PC_TYPE(occ[from]);
    vic_pt = (fl == MF_EP) ? PT_PAWN : PC_TYPE(occ[to]);

    swap = (int16_t)(SEE_VAL[vic_pt] - threshold);
    if (MV_IS_PROMO(m)) {
        uint8_t ppt = MV_PROMO_PT(m);
        swap = (int16_t)(swap + SEE_VAL[ppt] - SEE_VAL[PT_PAWN]);
        att_pt = ppt;
    }
    if (swap < 0) return 0;

    swap = (int16_t)(SEE_VAL[att_pt] - swap);
    if (swap <= 0) return 1; /* Even if attacker is captured for free, still >= threshold! */

    /* Zero-memcpy in-place exchange simulation (typically restores only 1..3 bytes!) */
    saved_sq[n_saved] = from;
    saved_pc[n_saved] = occ[from];
    n_saved++;
    occ[from] = PC_EMPTY;

    if (fl == MF_EP) {
        uint8_t ep_cap = (b->side == WHITE) ? (uint8_t)(to - 16u) : (uint8_t)(to + 16u);
        saved_sq[n_saved] = ep_cap;
        saved_pc[n_saved] = occ[ep_cap];
        n_saved++;
        occ[ep_cap] = PC_EMPTY;
    }

    side = (uint8_t)(b->side ^ 1u);

    for (;;) {
        uint8_t lva_pt = 7;
        uint8_t lva_sq = find_lva(occ, b, to, side, &lva_pt);
        if (lva_sq == SQ_NONE) break;

        res ^= 1;
        saved_sq[n_saved] = lva_sq;
        saved_pc[n_saved] = occ[lva_sq];
        n_saved++;
        occ[lva_sq] = PC_EMPTY;

        if (lva_pt == PT_KING) {
            uint8_t opp_pt = 7;
            if (find_lva(occ, b, to, (uint8_t)(side ^ 1u), &opp_pt) != SQ_NONE) {
                res ^= 1;
            }
            break;
        }

        swap = (int16_t)(SEE_VAL[lva_pt] - swap);
        if (swap < res) break;

        side ^= 1u;
        if (n_saved >= 18) break;
    }

    /* Restore mutated squares in reverse order */
    while (--n_saved >= 0) {
        occ[saved_sq[n_saved]] = saved_pc[n_saved];
    }

    return res;
}
#endif

/* Fast pseudo-legal validation for TT moves before calling movegen_all() */
#ifdef __m68k__
__attribute__((optimize("Os")))
#endif
int is_pseudo_legal(const Board *b, HMove m)
{
    uint8_t us, them, from, to, pc, pt, cap;
    uint16_t fl;
    if (m == MV_NONE) return 0;

    us   = b->side;
    them = (uint8_t)(us ^ 1u);
    from = MV_FROM88(m);
    to   = MV_TO88(m);
    fl   = MV_FLAGS(m);
    pc   = b->sq[from];

    if (pc == PC_EMPTY || PC_COLOR(pc) != us) return 0;
    pt  = PC_TYPE(pc);
    cap = b->sq[to];

    if (fl == MF_EP) {
        if (pt != PT_PAWN || to != b->ep_sq || cap != PC_EMPTY) return 0;
        {
            int8_t d = (int8_t)(to - from);
            if (us == WHITE) return (d == 15 || d == 17);
            else             return (d == -15 || d == -17);
        }
    }

    if (fl == MF_CASTLE_K || fl == MF_CASTLE_Q) {
        if (pt != PT_KING) return 0;
        if (us == WHITE) {
            if (from != SQ_E1) return 0;
            if (fl == MF_CASTLE_K) {
                return (to == SQ_G1) && (b->castle & CASTLE_WK) &&
                       b->sq[SQ_F1] == PC_EMPTY && b->sq[SQ_G1] == PC_EMPTY &&
                       !is_square_attacked(b, SQ_E1, BLACK) &&
                       !is_square_attacked(b, SQ_F1, BLACK) &&
                       !is_square_attacked(b, SQ_G1, BLACK);
            } else {
                return (to == SQ_C1) && (b->castle & CASTLE_WQ) &&
                       b->sq[SQ_D1] == PC_EMPTY && b->sq[SQ_C1] == PC_EMPTY && b->sq[SQ_B1] == PC_EMPTY &&
                       !is_square_attacked(b, SQ_E1, BLACK) &&
                       !is_square_attacked(b, SQ_D1, BLACK) &&
                       !is_square_attacked(b, SQ_C1, BLACK);
            }
        } else {
            if (from != SQ_E8) return 0;
            if (fl == MF_CASTLE_K) {
                return (to == SQ_G8) && (b->castle & CASTLE_BK) &&
                       b->sq[SQ_F8] == PC_EMPTY && b->sq[SQ_G8] == PC_EMPTY &&
                       !is_square_attacked(b, SQ_E8, WHITE) &&
                       !is_square_attacked(b, SQ_F8, WHITE) &&
                       !is_square_attacked(b, SQ_G8, WHITE);
            } else {
                return (to == SQ_C8) && (b->castle & CASTLE_BQ) &&
                       b->sq[SQ_D8] == PC_EMPTY && b->sq[SQ_C8] == PC_EMPTY && b->sq[SQ_B8] == PC_EMPTY &&
                       !is_square_attacked(b, SQ_E8, WHITE) &&
                       !is_square_attacked(b, SQ_D8, WHITE) &&
                       !is_square_attacked(b, SQ_C8, WHITE);
            }
        }
    }

    if (MV_IS_CAP(m)) {
        if (cap == PC_EMPTY || PC_COLOR(cap) != them) return 0;
    } else {
        if (cap != PC_EMPTY) return 0;
    }

    if (pt == PT_PAWN) {
        int8_t fwd = (us == WHITE) ? 16 : -16;
        uint8_t r = SQ_RANK(from);
        uint8_t promo_r = (us == WHITE) ? 6u : 1u;
        if (MV_IS_PROMO(m) != (r == promo_r)) return 0;

        if (fl == MF_DBL_PAWN) {
            uint8_t start_r = (us == WHITE) ? 1u : 6u;
            return (r == start_r) && (to == (uint8_t)(from + 2 * fwd)) &&
                   (b->sq[(uint8_t)(from + fwd)] == PC_EMPTY);
        }
        if (MV_IS_CAP(m)) {
            int8_t d = (int8_t)(to - from);
            return (d == fwd - 1 || d == fwd + 1);
        }
        return (to == (uint8_t)(from + fwd));
    }

    if (MV_IS_PROMO(m) || fl == MF_DBL_PAWN) return 0;

    {
        int16_t idx = (int16_t)(128 + (int16_t)to - (int16_t)from);
        if (!(DELTA_ATK[idx] & PC_ATK_BIT[pc])) return 0;
        if (IS_SLIDER(pt)) {
            int8_t step = DELTA_STEP[idx];
            uint8_t cur = (uint8_t)(from + step);
            while (cur != to) {
                if (b->sq[cur] != PC_EMPTY) return 0;
                cur = (uint8_t)(cur + step);
            }
        }
    }
    return 1;
}

static inline void list_remove(uint8_t *list, uint8_t *cnt, uint8_t *pidx,
                               uint8_t sq88, uint8_t *saved_idx)
{
    uint8_t idx = pidx[sq88];
    uint8_t last = (uint8_t)(--(*cnt));
    *saved_idx = idx;
    if (idx != last) {
        uint8_t moved = list[last];
        list[idx] = moved;
        pidx[moved] = idx;
    }
}

static inline void list_restore(uint8_t *list, uint8_t *cnt, uint8_t *pidx,
                                uint8_t sq88, uint8_t saved_idx)
{
    uint8_t last = (*cnt)++;
    if (saved_idx != last) {
        uint8_t moved = list[saved_idx];
        list[last] = moved;
        pidx[moved] = last;
    }
    list[saved_idx] = sq88;
    pidx[sq88] = saved_idx;
}

static inline void list_move(uint8_t *list, uint8_t *pidx, uint8_t from88, uint8_t to88)
{
    uint8_t idx = pidx[from88];
    list[idx] = to88;
    pidx[to88] = idx;
}

#if defined(__GNUC__)
#define B_NOINLINE __attribute__((noinline))
#else
#define B_NOINLINE
#endif

#ifdef __m68k__
/* Verify exact m68k struct offsets used by make_move_fast / make_move_search / unmake_move in m68k_hot.S */
typedef char _chk_b_pidx[(offsetof(Board, pidx) == 308) ? 1 : -1];
typedef char _chk_b_castle[(offsetof(Board, castle) == 437) ? 1 : -1];
typedef char _chk_b_hm[(offsetof(Board, halfmove) == 439) ? 1 : -1];
typedef char _chk_b_hash[(offsetof(Board, hash) == 440) ? 1 : -1];
typedef char _chk_b_hhi[(offsetof(Board, hash_hi) == 444) ? 1 : -1];
typedef char _chk_b_phase[(offsetof(Board, phase) == 446) ? 1 : -1];
typedef char _chk_b_mat[(offsetof(Board, mat) == 448) ? 1 : -1];
typedef char _chk_b_acc[(offsetof(Board, acc) == 450) ? 1 : -1];
typedef char _chk_b_ply[(offsetof(Board, ply) == 454) ? 1 : -1];
typedef char _chk_b_hhash[(offsetof(Board, hist_hash) == 456) ? 1 : -1];
typedef char _chk_b_hhhi[(offsetof(Board, hist_hash_hi) == 2504) ? 1 : -1];
typedef char _chk_u_side[(offsetof(Undo, saved_side) == 6) ? 1 : -1];
typedef char _chk_u_hash[(offsetof(Undo, hash) == 10) ? 1 : -1];
typedef char _chk_u_phase[(offsetof(Undo, phase) == 16) ? 1 : -1];
typedef char _chk_u_mat[(offsetof(Undo, mat) == 18) ? 1 : -1];
#endif

B_NOINLINE void make_move_promo(Board *b, Undo *u, int m, int us, int from, int to)
{
    uint8_t ppt = MV_PROMO_PT((HMove)m);
    uint8_t ppc = MAKE_PC((uint8_t)us, ppt);
    uint8_t slot;
    const PcSqEntry *et = &PCSQ_TBL[ppc][to];

    list_remove(b->pwlist[us], &b->pwcount[us], b->pidx, (uint8_t)from, &u->promo_pidx);
    slot = b->npcount[us]++;
    b->nplist[us][slot] = (uint8_t)to;
    b->pidx[to] = slot;

    b->sq[to]   = ppc;
    b->hash    ^= et->zob;
    b->hash_hi ^= et->zob_hi;
    b->phase   += (int8_t)PHASE_WT[ppt];
    b->mat      = (int16_t)(b->mat + MAT_SKIP_PC[ppc] - MAT_SKIP_PC[MAKE_PC((uint8_t)us, PT_PAWN)]);
}

B_NOINLINE void make_move_castle(Board *b, int us, int from, int fl)
{
    uint8_t rf, rt;
    uint8_t rook = MAKE_PC((uint8_t)us, PT_ROOK);
    const PcSqEntry *erf, *ert;
    if (fl == MF_CASTLE_K) { rf = (uint8_t)(from + 3); rt = (uint8_t)(from + 1); }
    else                   { rf = (uint8_t)(from - 4); rt = (uint8_t)(from - 1); }
    erf = &PCSQ_TBL[rook][rf];
    ert = &PCSQ_TBL[rook][rt];
    b->sq[rf] = PC_EMPTY;
    b->sq[rt] = rook;
    list_move(b->nplist[us], b->pidx, rf, rt);
    b->hash    ^= erf->zob ^ ert->zob;
    b->hash_hi ^= erf->zob_hi ^ ert->zob_hi;
    if (b->acc) {
        NnueAcc *acc = b->acc;
        acc->rk_pc   = rook;
        acc->rk_from = rf;
        acc->rk_to   = rt;
    }
}

#ifndef __m68k__
int make_move_fast(Board *b, HMove m, Undo *u, int in_chk)
{
    uint8_t us    = b->side;
    uint8_t them  = (uint8_t)(us ^ 1u);
    int16_t from  = (int16_t)MV_FROM88(m);
    int16_t to    = (int16_t)MV_TO88(m);
    uint16_t fl   = MV_FLAGS(m);
    uint8_t pc    = b->sq[from];
    uint8_t pt    = PC_TYPE(pc);
    const PcSqEntry *prow = PCSQ_ROW[pc];
    const PcSqEntry *ef   = &prow[from];
    const PcSqEntry *et;

    /* Save undo state */
    u->move       = m;
    u->captured   = PC_EMPTY;
    u->cap_sq     = (uint8_t)to;
    u->cap_idx    = 0;
    u->promo_pidx = 0;
    u->saved_side = b->side;
    u->castle     = b->castle;
    u->ep_sq      = b->ep_sq;
    u->halfmove   = b->halfmove;
    u->phase      = b->phase;
    u->mat        = b->mat;
    u->hash       = b->hash;
    u->hash_hi    = b->hash_hi;

    /* Lazy NNUE delta push (pointer increment: 8 cycles, ZERO MULU!) */
    if (b->acc) {
        NnueAcc *acc = ++b->acc;
        if (pt == PT_KING && ((from ^ to) & 4)) {
            acc->dirty_w = (us == WHITE) ? 2u : 1u;
            acc->dirty_b = (us == BLACK) ? 2u : 1u;
        } else {
            acc->dirty_w = 1u;
            acc->dirty_b = 1u;
        }
        acc->mv_pc    = pc;
        acc->mv_from  = (uint8_t)from;
        acc->mv_to_pc = pc;
        acc->mv_to    = (uint8_t)to;
        acc->cap_pc   = PC_EMPTY;
        acc->rk_pc    = PC_EMPTY;
    }

    /* Clear old EP */
    if (b->ep_sq != SQ_NONE) {
        uint8_t ef_file = SQ_FILE(b->ep_sq);
        b->hash    ^= ZOB_EP[ef_file];
        b->hash_hi ^= ZOB_EP_HI[ef_file];
        b->ep_sq    = SQ_NONE;
    }

    b->halfmove++;

    /* Handle captures */
    if (MV_IS_CAP(m)) {
        int16_t csq = to;
        uint8_t cap, cpt;
        const PcSqEntry *ec;
        if (fl == MF_EP) {
            csq = (us == WHITE) ? (int16_t)(to - 16) : (int16_t)(to + 16);
            u->cap_sq = (uint8_t)csq;
        }
        cap = b->sq[csq];
        cpt = PC_TYPE(cap);
        ec  = &PCSQ_ROW[cap][csq];

        u->captured = cap;
        if (b->acc) {
            NnueAcc *acc = b->acc;
            acc->cap_pc = cap;
            acc->cap_sq = (uint8_t)csq;
        }
        b->sq[csq] = PC_EMPTY;
        if (cpt == PT_PAWN) {
            list_remove(b->pwlist[them], &b->pwcount[them], b->pidx, (uint8_t)csq, &u->cap_idx);
        } else {
            list_remove(b->nplist[them], &b->npcount[them], b->pidx, (uint8_t)csq, &u->cap_idx);
            b->phase -= (int8_t)PHASE_WT[cpt];
        }
        b->hash    ^= ec->zob;
        b->hash_hi ^= ec->zob_hi;
        b->mat      = (int16_t)(b->mat - MAT_SKIP_PC[cap]);
        b->halfmove = 0;
    }

    /* Remove moving piece from origin */
    b->sq[from] = PC_EMPTY;
    b->hash    ^= ef->zob;
    b->hash_hi ^= ef->zob_hi;

    if (pt == PT_PAWN) {
        b->halfmove = 0;
    }

    /* Place piece at destination (or promoted piece) */
    if (MV_IS_PROMO(m)) {
        make_move_promo(b, u, m, us, (uint8_t)from, (uint8_t)to);
        if (b->acc) {
            b->acc->mv_to_pc = b->sq[to];
        }
    } else {
        et = &prow[to];
        b->sq[to]   = pc;
        b->hash    ^= et->zob;
        b->hash_hi ^= et->zob_hi;
        if (pt == PT_PAWN) {
            list_move(b->pwlist[us], b->pidx, (uint8_t)from, (uint8_t)to);
            if (fl == MF_DBL_PAWN) {
                uint8_t ep_cap = MAKE_PC(them, PT_PAWN);
                if ((!SQ_OFFBOARD((uint8_t)(to - 1u)) && b->sq[to - 1u] == ep_cap) ||
                    (!SQ_OFFBOARD((uint8_t)(to + 1u)) && b->sq[to + 1u] == ep_cap)) {
                    b->ep_sq = (us == WHITE) ? (uint8_t)(from + 16u) : (uint8_t)(from - 16u);
                    {
                        uint8_t ef_file = SQ_FILE(b->ep_sq);
                        b->hash    ^= ZOB_EP[ef_file];
                        b->hash_hi ^= ZOB_EP_HI[ef_file];
                    }
                }
            }
        } else {
            list_move(b->nplist[us], b->pidx, (uint8_t)from, (uint8_t)to);
            if (fl == MF_CASTLE_K || fl == MF_CASTLE_Q) {
                make_move_castle(b, us, (uint8_t)from, fl);
            }
        }
    }

#ifdef C3
    if (b->acc) {
        NnueAcc *a = b->acc;
        a->pawn_key = a[-1].pawn_key ^ PCSQ_TBL[pc][from+8].pad ^
                      PCSQ_TBL[b->sq[to]][to+8].pad ^ PCSQ_TBL[u->captured][u->cap_sq+8].pad;
    }
#endif
    /* Update castling rights */
    if (b->castle) {
        uint8_t nc = (uint8_t)(b->castle & CASTLE_MASK[from] & CASTLE_MASK[to]);
        if (nc != b->castle) {
            b->hash    ^= ZOB_CASTLE[b->castle] ^ ZOB_CASTLE[nc];
            b->hash_hi ^= ZOB_CASTLE_HI[b->castle] ^ ZOB_CASTLE_HI[nc];
            b->castle   = nc;
        }
    }

    b->side     = them;
    b->hash    ^= ZOB_SIDE;
    b->hash_hi ^= ZOB_SIDE_HI;

    b->ply++;
    if (b->ply < MAX_GAME_HIST) {
        b->hist_hash[b->ply]    = b->hash;
        b->hist_hash_hi[b->ply] = b->hash_hi;
    }

    /* Fast legality check: skip king-attack scan on ~82% of moves when not in check! */
    {
        uint8_t ksq = b->nplist[us][0];
        if (in_chk || pt == PT_KING || fl == MF_EP ||
            (DELTA_ATK[128 + (int16_t)from - (int16_t)ksq] & (ATK_B | ATK_R))) {
            if (is_square_attacked(b, ksq, them)) {
                unmake_move(b, u);
                return 0;
            }
        }
    }
    return 1;
}

int make_move_search(Board *b, HMove m, Undo *u, int in_chk)
{
    int16_t ksq, to, from;
    uint8_t pc;
    uint16_t fl;
    if (!make_move_fast(b, m, u, in_chk)) return 0;
    ksq  = (int16_t)b->nplist[b->side][0];
    to   = (int16_t)MV_TO88(m);
    from = (int16_t)MV_FROM88(m);
    pc   = b->sq[to];
    fl   = MV_FLAGS(m);
    if ((DELTA_ATK[128 + ksq - to] & PC_ATK_BIT[pc]) ||
        (DELTA_ATK[128 + ksq - from] & (ATK_B | ATK_R)) ||
        fl == MF_EP || fl == MF_CASTLE_K || fl == MF_CASTLE_Q) {
        return is_square_attacked(b, (int)ksq, (int)(b->side ^ 1u)) ? 2 : 1;
    }
    return 1;
}

int make_move(Board *b, HMove m, Undo *u)
{
    return make_move_fast(b, m, u, 1);
}

void unmake_move(Board *b, const Undo *u)
{
    HMove m       = u->move;
    uint8_t them  = b->side;
    uint8_t us    = (uint8_t)(them ^ 1u);
    uint8_t from  = MV_FROM88(m);
    uint8_t to    = MV_TO88(m);
    uint16_t fl   = MV_FLAGS(m);

    b->ply--;
    if (b->acc) b->acc--;
    b->side      = us;
    b->castle    = u->castle;
    b->ep_sq     = u->ep_sq;
    b->halfmove  = u->halfmove;
    b->phase     = u->phase;
    b->mat       = u->mat;
    b->hash      = u->hash;
    b->hash_hi   = u->hash_hi;

    if (MV_IS_PROMO(m)) {
        /* Pop promoted piece from end of nplist, restore pawn to pwlist */
        b->npcount[us]--;
        list_restore(b->pwlist[us], &b->pwcount[us], b->pidx, from, u->promo_pidx);
        b->sq[from] = MAKE_PC(us, PT_PAWN);
        b->sq[to]   = PC_EMPTY;
    } else {
        uint8_t pc = b->sq[to];
        b->sq[from] = pc;
        b->sq[to]   = PC_EMPTY;
        if (PC_TYPE(pc) == PT_PAWN) {
            list_move(b->pwlist[us], b->pidx, to, from);
        } else {
            list_move(b->nplist[us], b->pidx, to, from);
            if (fl == MF_CASTLE_K || fl == MF_CASTLE_Q) {
                uint8_t rf, rt;
                uint8_t rook = MAKE_PC(us, PT_ROOK);
                if (fl == MF_CASTLE_K) { rf = (uint8_t)(from + 3u); rt = (uint8_t)(from + 1u); }
                else                   { rf = (uint8_t)(from - 4u); rt = (uint8_t)(from - 1u); }
                b->sq[rt] = PC_EMPTY;
                b->sq[rf] = rook;
                list_move(b->nplist[us], b->pidx, rt, rf);
            }
        }
    }

    if (u->captured != PC_EMPTY) {
        b->sq[u->cap_sq] = u->captured;
        if (PC_TYPE(u->captured) == PT_PAWN) {
            list_restore(b->pwlist[them], &b->pwcount[them], b->pidx, u->cap_sq, u->cap_idx);
        } else {
            list_restore(b->nplist[them], &b->npcount[them], b->pidx, u->cap_sq, u->cap_idx);
        }
    }
}
#else
int make_move(Board *b, HMove m, Undo *u)
{
    return make_move_fast(b, m, u, 1);
}
#endif

void make_null_move(Board *b, Undo *u)
{
    u->ep_sq    = b->ep_sq;
    u->halfmove = b->halfmove;
    u->hash     = b->hash;
    u->hash_hi  = b->hash_hi;

    if (b->ep_sq != SQ_NONE) {
        uint8_t ef = SQ_FILE(b->ep_sq);
        b->hash    ^= ZOB_EP[ef];
        b->hash_hi ^= ZOB_EP_HI[ef];
        b->ep_sq    = SQ_NONE;
    }
    b->side     ^= 1u;
    b->hash     ^= ZOB_SIDE;
    b->hash_hi  ^= ZOB_SIDE_HI;
    b->halfmove++;
    b->ply++;
    if (b->ply < MAX_GAME_HIST) {
        b->hist_hash[b->ply]    = b->hash;
        b->hist_hash_hi[b->ply] = b->hash_hi;
    }
}

void unmake_null_move(Board *b, const Undo *u)
{
    b->ply--;
    b->side    ^= 1u;
    b->ep_sq    = u->ep_sq;
    b->halfmove = u->halfmove;
    b->hash     = u->hash;
    b->hash_hi  = u->hash_hi;
}

int is_repetition_or_fifty(const Board *b)
{
    int i, lim, hm = (int)b->halfmove;
    uint32_t h;
    if (hm >= 100) return 1;
    if (hm < 4) return 0;
    lim = (int)b->ply - hm;
    if (lim < 0) lim = 0;
    /* ply-2 can never repeat (two half-moves cannot cancel; null-null is forbidden),
     * so start at ply-4 and hoist the MAX_GAME_HIST bound out of the loop. */
    i = (int)b->ply - 4;
    while (i >= MAX_GAME_HIST) i -= 2;
    h  = b->hash;
    /* A FEN can have a halfmove clock but no recorded plies. Form an
     * address only inside the loop, never before the history array. */
    for (; i >= lim; i -= 2) {
        if (b->hist_hash[i] == h && b->hist_hash_hi[i] == b->hash_hi) return 1;
    }
    return 0;
}

void move_to_str(HMove m, char *buf)
{
    static const char PROMO_CH[4] = { 'n', 'b', 'r', 'q' };
    uint8_t from = MV_FROM88(m);
    uint8_t to   = MV_TO88(m);
    buf[0] = (char)('a' + SQ_FILE(from));
    buf[1] = (char)('1' + SQ_RANK(from));
    buf[2] = (char)('a' + SQ_FILE(to));
    buf[3] = (char)('1' + SQ_RANK(to));
    if (MV_IS_PROMO(m)) {
        buf[4] = PROMO_CH[MV_PROMO_PT(m) - PT_KNIGHT];
        buf[5] = '\0';
    } else {
        buf[4] = '\0';
    }
}

HMove move_from_str(const Board *b, const char *str)
{
    HMove list[MAX_MOVES];
    int n, i;
    char tmp[8];
    Board copy = *b;
    copy.acc = NULL;
    n = movegen_all(&copy, list);
    for (i = 0; i < n; i++) {
        Undo u;
        if (!make_move(&copy, list[i], &u)) continue;
        unmake_move(&copy, &u);
        move_to_str(list[i], tmp);
        if (strncmp(tmp, str, strlen(tmp)) == 0) return list[i];
    }
    return MV_NONE;
}
