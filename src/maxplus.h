#ifndef MAXPLUS_H
#define MAXPLUS_H

#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>

#define MACPLUS_CLOCK_HZ        7833600ULL
#define MACPLUS_CYCLES_PER_TICK 130240ULL      /* 7833600 / 60.14742 Hz */
#define MACPLUS_TICK_HZ         60.14742
#define MACPLUS_RAM_SIZE        (4u * 1024u * 1024u)
#define MACPLUS_ROM_SIZE        (128u * 1024u)
#define MACPLUS_EXTN_BASE       0x00F40000u
#define MACPLUS_SCREEN_W        512
#define MACPLUS_SCREEN_H        342
#define MACPLUS_SCREEN_BYTES    ((MACPLUS_SCREEN_W * MACPLUS_SCREEN_H) / 8)
#define MACPLUS_SCREEN_MAIN     0x003FA700u
#define MACPLUS_SCREEN_ALT      0x003F2700u

#define MACPLUS_MAX_DRIVES      4

typedef enum {
    CORE_INTERP = 0,
    CORE_JIT    = 1
} macplus_core_t;

typedef struct macplus_opts {
    bool   relax_slice;   /* --relax-slice: skip exact slice-end interpreter tails */
    bool   no_align;      /* --no-align-check: omit 68000 odd-address checks on RAM/ROM */
    bool   static_cycles; /* --static-cycles: static average cycles for MUL/SHIFT/BIT/SCC */
    bool   fast_smc;      /* --fast-smc: omit inline dirty[] store probes; invalidate via .Sony + traps */
    bool   idle_skip;     /* --idle-skip: fast-forward OS GetNextEvent/EventAvail idle spins */
    bool   hle;           /* --hle: native A-line Toolbox HLE (_BlockMove, etc.) */
    double clock_scale;   /* --clock-scale F: effective CPU clock multiplier (default 1.0) */
} macplus_opts_t;

typedef struct macplus macplus_t;

/* ---- Machine lifecycle ---- */
macplus_t *macplus_create(macplus_core_t core);
macplus_t *macplus_create_opts(macplus_core_t core, const macplus_opts_t *opts);
void       macplus_destroy(macplus_t *m);
int        macplus_load_rom(macplus_t *m, const char *path);
int        macplus_insert_disk(macplus_t *m, const char *path, bool read_only);
void       macplus_reset(macplus_t *m);

/* ---- Execution ---- */
void       macplus_run_ticks(macplus_t *m, uint32_t ticks);
void       macplus_run_cycles(macplus_t *m, uint64_t cycles);

/* ---- Inspection & Input ---- */
uint8_t    macplus_peek8(const macplus_t *m, uint32_t addr);
void       macplus_poke8(macplus_t *m, uint32_t addr, uint8_t val);
const uint8_t *macplus_framebuffer(const macplus_t *m);
uint64_t   macplus_cycles(const macplus_t *m);
uint64_t   macplus_ticks(const macplus_t *m);
double     macplus_time_sec(const macplus_t *m);
uint32_t   macplus_pc(const macplus_t *m);

void       macplus_key_event(macplus_t *m, int mac_keycode, bool down);
void       macplus_mouse_pos(macplus_t *m, int x, int y);
void       macplus_mouse_delta(macplus_t *m, int dx, int dy);
void       macplus_mouse_button(macplus_t *m, bool down);

/* ---- Instant In-Memory Save-States ---- */
typedef struct macplus_snap macplus_snap_t;
macplus_snap_t *macplus_snap_create(const macplus_t *m);
int             macplus_snap_restore(macplus_t *m, const macplus_snap_t *snap);
void            macplus_snap_destroy(macplus_snap_t *snap);

/* ---- Screen dump helper ---- */
int        macplus_save_pbm(const macplus_t *m, const char *path);

/* ---- Internal callbacks between machine and devices ---- */
void       macplus_set_overlay(macplus_t *m, bool on);
void       macplus_update_ipl(macplus_t *m);
uint64_t   macplus_now_cycles(const macplus_t *m);
void       macplus_schedule_resync(macplus_t *m);

/* ---- Internal memory helpers for devices (.Sony, Mouse) ---- */
uint8_t    macplus_vm_rd8(macplus_t *m, uint32_t addr);
uint16_t   macplus_vm_rd16(macplus_t *m, uint32_t addr);
uint32_t   macplus_vm_rd32(macplus_t *m, uint32_t addr);
void       macplus_vm_wr8(macplus_t *m, uint32_t addr, uint8_t v);
void       macplus_vm_wr16(macplus_t *m, uint32_t addr, uint16_t v);
void       macplus_vm_wr32(macplus_t *m, uint32_t addr, uint32_t v);

#endif /* MAXPLUS_H */
