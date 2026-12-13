/* jit_coverage.c: which of the executed opcodes (an OPHIST dump of the flat core, see tools/chess68k/src/fastcore.cpp) the JIT decoder translates.
 * usage: jit_coverage [-68000] <ophist-file>...   The extension words are taken as zero (no full-format EA is seen), so this is an upper bound. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../m68k_jit.h"

static uint8_t mem[64];
static uint16_t cyc[65536];

int main(int argc, char **argv)
{
    int m68000 = 0, first = 1;
    if (argc > 1 && !strcmp(argv[1], "-68000")) { m68000 = 1; first = 2; }
    static m68k_jit_state_t st;
    st.addr_mask = m68000 ? 0x00ffffffu : 0xffffffffu;
    st.mode68000 = (uint32_t)m68000;
    st.cyc_base = cyc;
    st.win[0].ptr = mem; st.win[0].base = 0; st.win[0].size = 4096;
    for (int f = first; f < argc; f++) {
        FILE *fp = fopen(argv[f], "r");
        if (!fp) { perror(argv[f]); return 1; }
        static unsigned long long cnt[65536];
        memset(cnt, 0, sizeof cnt);
        char line[256];
        unsigned long long total = 0, ok = 0, ctrl = 0;
        while (fgets(line, sizeof line, fp)) {
            unsigned op; unsigned long long n;
            if (sscanf(line, "%x %llu", &op, &n) == 2 && strncmp(line, "page", 4)) cnt[op] += n;
        }
        fclose(fp);
        static unsigned long long fb[65536];
        memset(fb, 0, sizeof fb);
        int nfb = 0;
        for (unsigned op = 0; op < 65536; op++) {
            if (!cnt[op]) continue;
            memset(mem, 0, sizeof mem);
            mem[0] = (uint8_t)(op >> 8); mem[1] = (uint8_t)op;
            m68k_ir_insn_t blk[1];
            int n = m68k_decode_block(&st, 0, blk, 1);
            total += cnt[op];
            if (n == 1 && blk[0].op != IR_FALLBACK) {
                ok += cnt[op];
                switch (blk[0].op) { case IR_BCC: case IR_BRA: case IR_BSR: case IR_DBCC: case IR_JMP: case IR_JSR: case IR_RTS: ctrl += cnt[op]; break; default: break; }
            } else { fb[op] = cnt[op]; nfb++; }
        }
        printf("%s: %llu instructions, translated %.3f%%, block-ending control transfers %.2f%% (mean block length %.2f)\n", argv[f], total,
               100.0 * ok / (double)total, 100.0 * ctrl / (double)total, (double)total / (double)(ctrl + (total - ok) + 1));
        /* the biggest fallbacks */
        for (int k = 0; k < 25; k++) {
            unsigned best = 0; unsigned long long bn = 0;
            for (unsigned op = 0; op < 65536; op++) if (fb[op] > bn) { bn = fb[op]; best = op; }
            if (!bn) break;
            printf("  fallback %04x  %12llu  %.3f%%\n", best, bn, 100.0 * bn / (double)total);
            fb[best] = 0;
        }
        (void)nfb;
    }
    return 0;
}
