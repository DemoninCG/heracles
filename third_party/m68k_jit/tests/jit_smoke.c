/* Hand-assembled programs through the real code generator. Run with make check. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include "../m68k_jit.h"

static uint8_t ram[0x10000];
static uint16_t cyc[65536];

static uint32_t rd_cb(void *c, uint32_t a, int sz) { (void)c; uint32_t v = 0; for (int i = 0; i < sz; i++) v = v << 8 | (a + i < sizeof ram ? ram[a + i] : 0xee); return v; }
static uint32_t rd8(void *c, uint32_t a) { return rd_cb(c, a, 1); }
static uint32_t rd16(void *c, uint32_t a) { return rd_cb(c, a, 2); }
static uint32_t rd32(void *c, uint32_t a) { return rd_cb(c, a, 4); }
static void wr_cb(uint32_t a, uint32_t v, int sz) { for (int i = 0; i < sz; i++) if (a + i < sizeof ram) ram[a + i] = (uint8_t)(v >> (8 * (sz - 1 - i))); }
static void wr8(void *c, uint32_t a, uint32_t v) { (void)c; wr_cb(a, v, 1); }
static void wr16(void *c, uint32_t a, uint32_t v) { (void)c; wr_cb(a, v, 2); }
static void wr32(void *c, uint32_t a, uint32_t v) { (void)c; wr_cb(a, v, 4); }
static uint32_t fallback_pc;
static int fb(void *c, m68k_jit_state_t *st) { if (c == ram) fallback_pc = st->pc; return 1; }

static int fails;
#define CHECK(cond, ...) do { if (!(cond)) { fails++; printf("FAIL line %d: ", __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)

static void put16(uint32_t a, uint16_t v) { ram[a] = (uint8_t)(v >> 8); ram[a + 1] = (uint8_t)v; }

int main(void)
{
    for (int i = 0; i < 65536; i++) cyc[i] = 4;
    m68k_jit_t *j = m68k_jit_create();
    if (!j) { printf("jit_create failed\n"); return 1; }
    static m68k_jit_state_t st;
    st.addr_mask = 0xffffffffu;
    st.cyc_base = cyc;
    st.win[0].ptr = ram; st.win[0].base = 0; st.win[0].size = sizeof ram; st.win[0].wr = 1;
    st.host_ctx = NULL; st.rd8 = rd8; st.rd16 = rd16; st.rd32 = rd32; st.wr8 = wr8; st.wr16 = wr16; st.wr32 = wr32; st.exec_fallback_1 = fb;
    st.cyc_bcc_notake_b = -2; st.cyc_bcc_notake_w = 2; st.cyc_dbcc_exp = 2; st.cyc_dbcc_noexp = -2; st.cyc_shift = 2; st.cyc_movem_w = 4; st.cyc_movem_l = 8;

    /* program 1: moveq/add/move, then a countdown loop (dbf) and a final spin */
    uint32_t p = 0x1000;
    put16(p, 0x7005); p += 2;                     /* moveq #5,d0 */
    put16(p, 0x7207); p += 2;                     /* moveq #7,d1 */
    put16(p, 0xd081); p += 2;                     /* add.l d1,d0 */
    put16(p, 0x2080); p += 2;                     /* move.l d0,(a0) */
    put16(p, 0x7400 | 9); p += 2;                 /* moveq #9,d2 */
    uint32_t loop = p;
    put16(p, 0xd681); p += 2;                     /* add.l d1,d3 */
    put16(p, 0x51ca); p += 2; put16(p, (uint16_t)(loop - p)); p += 2;     /* dbf d2,loop */
    put16(p, 0x6000); put16(p + 2, 0xfffe);       /* bra.w to itself: the displacement -2 is relative to the extension word */
    st.pc = 0x1000; st.a[0] = 0x2000; st.icount = 5000;
    int r = m68k_jit_run(j, &st);
    CHECK(r == M68K_JIT_DONE || r == M68K_JIT_TAIL, "run returned %d", r);
    CHECK(st.d[0] == 12, "d0=%u", st.d[0]);
    CHECK(st.d[1] == 7, "d1=%u", st.d[1]);
    CHECK(st.d[3] == 70, "d3=%u (10 iterations of +7)", st.d[3]);
    CHECK((st.d[2] & 0xffff) == 0xffff, "d2=%08x", st.d[2]);
    CHECK(ram[0x2003] == 12 && ram[0x2000] == 0, "mem %02x%02x%02x%02x", ram[0x2000], ram[0x2001], ram[0x2002], ram[0x2003]);
    CHECK(st.icount <= 0 || r == M68K_JIT_TAIL, "icount=%d", st.icount);

    /* Cross each host ABI boundary: cold memory outside the direct window,
     * register-count shift helper, store to a code page and fallback to C. */
    m68k_jit_flush(j, &st);
    st.host_ctx = ram;
    st.win[0].size = 0x2000;
    st.pc = 0x1100; st.icount = 5000;
    st.a[0] = 0x3000; st.a[1] = 0x1200;
    st.d[0] = 0x12345678; st.d[2] = 3;
    put16(0x1100, 0x2080);                        /* move.l d0,(a0) */
    put16(0x1102, 0x2210);                        /* move.l (a0),d1 */
    put16(0x1104, 0xe5a9);                        /* lsl.l d2,d1 */
    put16(0x1106, 0x2281);                        /* move.l d1,(a1) */
    put16(0x1108, 0x4afc);                        /* illegal -> fallback */
    r = m68k_jit_run(j, &st);
    CHECK(r == M68K_JIT_STOP && fallback_pc == 0x1108, "fallback %d at %08x", r, fallback_pc);
    CHECK(rd32(NULL, 0x3000) == 0x12345678, "cold write %08x", rd32(NULL, 0x3000));
    CHECK(rd32(NULL, 0x1200) == 0x91a2b3c0, "shift/store %08x", rd32(NULL, 0x1200));
    m68k_jit_print_stats(j, &st, stdout);
    m68k_jit_destroy(j);
    printf("jit_smoke: %s\n", fails ? "FAIL" : "PASS");
    return fails ? 1 : 0;
}
