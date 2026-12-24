/* Heracles 3.5 §19: Fast, compact boot-time RFC-1951 raw DEFLATE decompressor
 * for CODE 2 + dead newlib stdio/atexit/exit pruning.
 *
 * Linked into CODE 1 (Runtime segment) via local libretrocrt.a.
 * Uses local register variables + 8-bit fast LUT (~512 B on stack) + -O2 on
 * the inner decode loop only (~6.3 KB CODE 1 total, ~40-60 Mac ticks boot cost!).
 */
#include <stdint.h>
#include <stddef.h>

#ifdef __m68k__
#include <Resources.h>
#include <Memory.h>
#include <Processes.h>
#endif

#define FAST_BITS 8
#define FAST_MASK ((1u << FAST_BITS) - 1u)

typedef struct {
    uint16_t fast[1 << FAST_BITS]; /* low 9 bits = sym, high 7 bits = len (0 => slow) */
    uint16_t count[16];
    uint16_t sym[288];
} InfHuff;

static __attribute__((noinline)) void inf_build(InfHuff *h, const uint8_t *lens, int n)
{
    uint16_t offs[16];
    uint16_t code_start[16];
    int i, sum = 0, code = 0;

    for (i = 0; i < (1 << FAST_BITS); i++) h->fast[i] = 0;
    for (i = 0; i < 16; i++) h->count[i] = 0;
    for (i = 0; i < n; i++) h->count[lens[i]]++;
    h->count[0] = 0;

    for (i = 1; i < 16; i++) {
        offs[i] = (uint16_t)sum;
        sum += h->count[i];
        code = (code + h->count[i - 1]) << 1;
        code_start[i] = (uint16_t)code;
    }

    for (i = 0; i < n; i++) {
        int l = lens[i];
        if (!l) continue;
        h->sym[offs[l]++] = (uint16_t)i;
        if (l <= FAST_BITS) {
            unsigned c = code_start[l]++;
            unsigned rev = 0, b;
            for (b = 0; b < (unsigned)l; b++) {
                rev = (rev << 1) | (c & 1u);
                c >>= 1;
            }
            uint16_t entry = (uint16_t)(((unsigned)l << 9) | (unsigned)i);
            unsigned step = 1u << l;
            for (; rev < (1u << FAST_BITS); rev += step)
                h->fast[rev] = entry;
        }
    }
}

static __attribute__((noinline)) int inf_decode_slow(uint32_t *pbuf, int *pcnt, const InfHuff *h)
{
    uint32_t bb = *pbuf;
    int bc = *pcnt;
    int code = 0, first = 0, idx = 0, len;
    for (len = 1; len <= 15; len++) {
        int c = h->count[len];
        code = (code << 1) | (int)(bb & 1u);
        bb >>= 1;
        bc--;
        if (code - c < first) {
            *pbuf = bb;
            *pcnt = bc;
            return h->sym[idx + (code - first)];
        }
        idx += c;
        first = (first + c) << 1;
    }
    return -1;
}

static const uint16_t LEN_BASE[29] = {
    3,4,5,6,7,8,9,10,11,13,15,17,19,23,27,31,
    35,43,51,59,67,83,99,115,131,163,195,227,258
};
static const uint8_t LEN_EXT[29] = {
    0,0,0,0,0,0,0,0,1,1,1,1,2,2,2,2,
    3,3,3,3,4,4,4,4,5,5,5,5,0
};
static const uint16_t DIST_BASE[30] = {
    1,2,3,4,5,7,9,13,17,25,33,49,65,97,129,193,
    257,385,513,769,1025,1537,2049,3073,4097,6145,8193,12289,16385,24577
};
static const uint8_t DIST_EXT[30] = {
    0,0,0,0,1,1,2,2,3,3,4,4,5,5,6,6,
    7,7,8,8,9,9,10,10,11,11,12,12,13,13
};
static const uint8_t CL_ORD[19] = {
    16,17,18,0,8,7,9,6,10,5,11,4,12,3,13,2,14,1,15
};

#define FILL16() do { \
    if (bc < 16) { \
        if (in < in_end) { bb |= ((uint32_t)(*in++)) << bc; bc += 8; } \
        if (in < in_end) { bb |= ((uint32_t)(*in++)) << bc; bc += 8; } \
    } \
} while (0)

#define GETBITS(dst_var, nbits) do { \
    int _n = (nbits); \
    FILL16(); \
    (dst_var) = bb & ((1u << _n) - 1u); \
    bb >>= _n; \
    bc -= _n; \
} while (0)

#define DECODE_SYM(sym_var, htab) do { \
    uint16_t _fe; \
    FILL16(); \
    _fe = (htab).fast[bb & FAST_MASK]; \
    if (_fe) { \
        int _l = _fe >> 9; \
        bb >>= _l; \
        bc -= _l; \
        (sym_var) = (int)(_fe & 0x1FFu); \
    } else { \
        (sym_var) = inf_decode_slow(&bb, &bc, &(htab)); \
    } \
} while (0)

#ifdef __m68k__
__attribute__((optimize("O2")))
#endif
int h_inflate(const uint8_t *src, uint32_t src_len, uint8_t *dst, uint32_t dst_cap)
{
    const uint8_t *in = src;
    const uint8_t *in_end = src + src_len;
    uint32_t bb = 0;
    int bc = 0;
    InfHuff lh, dh;
    uint8_t lens[320];
    uint8_t *out = dst;
    uint8_t *out_end = dst + dst_cap;
    uint32_t bfinal, btype;

    do {
        GETBITS(bfinal, 1);
        GETBITS(btype, 2);

        if (btype == 0) {
            uint16_t len;
            int drop = bc & 7;
            bb >>= drop;
            bc -= drop;
            while (bc >= 8) { in--; bc -= 8; }
            bb = 0;
            if (in + 4 > in_end) return -1;
            len = (uint16_t)in[0] | ((uint16_t)in[1] << 8);
            in += 4;
            if (in + len > in_end || out + len > out_end) return -1;
            while (len--) *out++ = *in++;
            continue;
        }

        if (btype == 1) {
            int i;
            for (i = 0; i < 144; i++) lens[i] = 8;
            for (; i < 256; i++) lens[i] = 9;
            for (; i < 280; i++) lens[i] = 7;
            for (; i < 288; i++) lens[i] = 8;
            inf_build(&lh, lens, 288);
            for (i = 0; i < 32; i++) lens[i] = 5;
            inf_build(&dh, lens, 32);
        } else if (btype == 2) {
            uint32_t v;
            int hlit, hdist, hclen, i, tot;
            GETBITS(v, 5); hlit  = (int)v + 257;
            GETBITS(v, 5); hdist = (int)v + 1;
            GETBITS(v, 4); hclen = (int)v + 4;
            tot = hlit + hdist;
            for (i = 0; i < 19; i++) lens[i] = 0;
            for (i = 0; i < hclen; i++) { GETBITS(v, 3); lens[CL_ORD[i]] = (uint8_t)v; }
            inf_build(&lh, lens, 19);
            i = 0;
            while (i < tot) {
                int s;
                DECODE_SYM(s, lh);
                if (s < 0) return -1;
                if (s < 16) {
                    lens[i++] = (uint8_t)s;
                } else {
                    int rep;
                    uint8_t val = 0;
                    if (s == 16) {
                        if (i == 0) return -1;
                        val = lens[i - 1];
                        GETBITS(v, 2); rep = (int)v + 3;
                    } else if (s == 17) {
                        GETBITS(v, 3); rep = (int)v + 3;
                    } else {
                        GETBITS(v, 7); rep = (int)v + 11;
                    }
                    if (i + rep > tot) return -1;
                    while (rep--) lens[i++] = val;
                }
            }
            inf_build(&lh, lens, hlit);
            inf_build(&dh, lens + hlit, hdist);
        } else {
            return -1;
        }

        for (;;) {
            int s;
            DECODE_SYM(s, lh);
            if (s < 256) {
                if (s < 0 || out >= out_end) return -1;
                *out++ = (uint8_t)s;
            } else if (s == 256) {
                break;
            } else {
                int ds;
                uint32_t len, dist, ex;
                const uint8_t *cp;
                s -= 257;
                if (s >= 29) return -1;
                ex = LEN_EXT[s];
                if (ex) { GETBITS(len, (int)ex); len += LEN_BASE[s]; }
                else    { len = LEN_BASE[s]; }
                DECODE_SYM(ds, dh);
                if (ds < 0 || ds >= 30) return -1;
                ex = DIST_EXT[ds];
                if (ex) { GETBITS(dist, (int)ex); dist += DIST_BASE[ds]; }
                else    { dist = DIST_BASE[ds]; }
                if (dist == 0 || out - dst < (ptrdiff_t)dist || out + len > out_end) return -1;
                cp = out - dist;
                while (len--) *out++ = *cp++;
            }
        }
    } while (!bfinal);

    return (int)(out - dst);
}

#ifdef __m68k__
int atexit(void (*fn)(void))
{
    (void)fn;
    return 0;
}

void exit(int code)
{
    (void)code;
    ExitToShell();
    for (;;) {}
}

void heracles_unpack_seg(void *jtEntry)
{
    int16_t segID = *(const int16_t *)((const uint8_t *)jtEntry - 4);
    Handle h = GetResource('CODE', segID);
    Handle tmp;
    Size hsz;
    uint32_t raw_len, comp_len;
    if (!h) return;
    hsz = GetHandleSize(h);
    if (hsz < 8) return;
    if (*(const uint32_t *)(*h) != 0x4844464CUL) return;
    raw_len = ((const uint32_t *)(*h))[1];
    comp_len = (uint32_t)hsz - 8u;
    HNoPurge(h);
    tmp = NewHandle((Size)comp_len);
    if (!tmp) ExitToShell();
    HLock(h);
    HLock(tmp);
    BlockMove((const uint8_t *)(*h) + 8, *tmp, (Size)comp_len);
    HUnlock(h);
    SetHandleSize(h, (Size)raw_len);
    MoveHHi(h);
    HLock(h);
    if (h_inflate((const uint8_t *)(*tmp), comp_len, (uint8_t *)(*h), raw_len) != (int)raw_len)
        ExitToShell();
    HUnlock(tmp);
    DisposeHandle(tmp);
    HUnlock(h);
}
#endif
