/*
	MINEM68K.h

	Copyright (C) 2004 Bernd Schmidt, Paul C. Pratt

	You can redistribute this file and/or modify it under the terms
	of version 2 of the GNU General Public License as published by
	the Free Software Foundation.  You should have received a copy
	of the license along with this file; see the file COPYING.

	This file is distributed in the hope that it will be useful,
	but WITHOUT ANY WARRANTY; without even the implied warranty of
	MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
	license for more details.
*/

#ifdef MINEM68K_H
#error "header already included"
#else
#define MINEM68K_H
#endif

EXPORTPROC MINEM68K_Init(
	ui3b *fIPL);
#if SmallGlobals
EXPORTPROC MINEM68K_ReserveAlloc(void);
#endif

EXPORTPROC m68k_IPLchangeNtfy(void);
EXPORTPROC DiskInsertedPsuedoException(CPTR newpc, ui5b data);
EXPORTPROC m68k_reset(void);

EXPORTFUNC si5r GetCyclesRemaining(void);
EXPORTPROC SetCyclesRemaining(si5r n);

EXPORTPROC m68k_go_nCycles(ui5b n);

/*
	general purpose access of address space
	of emulated computer. (memory and
	memory mapped hardware.)
*/

EXPORTFUNC ui3r get_vm_byte(CPTR addr);
EXPORTFUNC ui4r get_vm_word(CPTR addr);
EXPORTFUNC ui5r get_vm_long(CPTR addr);

EXPORTPROC put_vm_byte(CPTR addr, ui3r b);
EXPORTPROC put_vm_word(CPTR addr, ui4r w);
EXPORTPROC put_vm_long(CPTR addr, ui5r l);

EXPORTPROC SetHeadATTel(ATTep p);
EXPORTFUNC ATTep FindATTel(CPTR addr);

/* chess68000 port */
EXPORTFUNC long long CM_total_executed(void);
EXPORTFUNC si5r CM_residual(void);
EXPORTPROC CM_set_trace(void *f);
EXPORTPROC CM_set_fIPL(ui3b *p);
EXPORTFUNC long long CM_insn_count(void);
EXPORTPROC CM_init_add(void);
EXPORTPROC CM_get_state(ui5r *d, ui5r *a, ui5r *sr, ui5r *pc);
EXPORTPROC CM_set_executed(long long n);
EXPORTPROC CM_set_trace_window(long long from, long long to);
EXPORTFUNC ui5r CM_get_last_src(void);
EXPORTPROC CM_set_ipl_at(__int128 at, long long clock);
EXPORTPROC CM_fold_static(void);
/* chess68000 JIT, 5 Dec 2026 (src/jit_bridge.c): see the end of MINEM68K.c */
extern int (*CM_jit_hook)(void);
EXPORTPROC CM_jit_get_state(ui5r *d, ui5r *a, ui5r *pc, ui5r *ccr);
EXPORTPROC CM_jit_set_state(const ui5r *d, const ui5r *a, ui5r pc, ui5r ccr);
EXPORTFUNC ui5r CM_jit_get_sr_hi(void);
EXPORTPROC CM_jit_set_sr_hi(ui5r sr_hi);
EXPORTFUNC si5r CM_jit_get_budget(void);
EXPORTPROC CM_jit_set_budget(si5r n);
EXPORTFUNC int CM_jit_must_look(void);
EXPORTFUNC int CM_jit_decode_cost(unsigned op);
EXPORTFUNC int CM_jit_step(void);
EXPORTPROC CM_snap_save(ui5r *out22);
EXPORTPROC CM_snap_load(const ui5r *in22);
