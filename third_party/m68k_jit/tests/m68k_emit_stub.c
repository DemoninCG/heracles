/* m68k_emit_stub.c: the milestone-0 stub of the JIT API (every instruction goes through exec_fallback_1). Used by `make build/jit_fuzz_stub`:
 * the harness against it must always report 0 mismatches (a self-test of the harness itself, and the way to compare two interpreters with -flatfb). */
#include <stdlib.h>
#include "../m68k_jit.h"
struct m68k_jit { int unused; };
m68k_jit_t *m68k_jit_create(void) { return calloc(1, sizeof(m68k_jit_t)); }
void m68k_jit_destroy(m68k_jit_t *j) { free(j); }
void m68k_jit_flush(m68k_jit_t *j, m68k_jit_state_t *st) { (void)j; (void)st; }
int m68k_jit_run(m68k_jit_t *j, m68k_jit_state_t *st)
{
    (void)j;
    while (st->icount > 0)
        if (st->exec_fallback_1(st->host_ctx, st)) return M68K_JIT_STOP;
    return M68K_JIT_DONE;
}
const char *m68k_jit_stat_name(int i) { (void)i; return ""; }
void m68k_jit_print_stats(const m68k_jit_t *j, const m68k_jit_state_t *st, void *file) { (void)j; (void)st; (void)file; }
