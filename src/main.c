#include "maxplus.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <time.h>
#endif

static double wall_now(void)
{
#ifdef _WIN32
    static LARGE_INTEGER freq;
    LARGE_INTEGER now;
    if (!freq.QuadPart) QueryPerformanceFrequency(&freq);
    QueryPerformanceCounter(&now);
    return (double)now.QuadPart / freq.QuadPart;
#else
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + (double)ts.tv_nsec * 1e-9;
#endif
}

static uint32_t fb_crc32(const uint8_t *p, size_t n)
{
    uint32_t c = 0xFFFFFFFFu;
    for (size_t i = 0; i < n; i++) {
        c ^= p[i];
        for (int b = 0; b < 8; b++) c = (c >> 1) ^ (0xEDB88320u & (0u - (c & 1u)));
    }
    return ~c;
}

static void usage(const char *prog)
{
    fprintf(stderr,
        "Usage: %s --rom <vMac.ROM> [--disk <img.dc42|dsk>] [--core jit|interp]\n"
        "          [--ticks <N>] [--bench <T1> <T2>] [--snap <out.pbm>] [--ctl]\n"
        "          [--fast] [--relax-slice] [--no-align-check] [--static-cycles]\n"
        "          [--fast-smc] [--idle-skip] [--hle] [--clock-scale <F>]\n", prog);
}

static void run_ctl(macplus_t *m)
{
    macplus_snap_t *snaps[16] = { 0 };
    char line[1536];
    while (fgets(line, sizeof(line), stdin)) {
        char cmd[32];
        if (sscanf(line, "%31s", cmd) != 1) continue;
        if (strcmp(cmd, "QUIT") == 0) {
            printf("@@ OK\n"); fflush(stdout);
            break;
        } else if (strcmp(cmd, "SAVE") == 0) {
            unsigned slot = 0;
            if (sscanf(line, "%*s %u", &slot) == 1 && slot < 16) {
                double t0 = wall_now();
                macplus_snap_destroy(snaps[slot]);
                snaps[slot] = macplus_snap_create(m);
                double ms = (wall_now() - t0) * 1000.0;
                printf("@@ OK %.3fms\n", ms);
            } else {
                printf("@@ ERR\n");
            }
            fflush(stdout);
        } else if (strcmp(cmd, "LOAD") == 0) {
            unsigned slot = 0;
            if (sscanf(line, "%*s %u", &slot) == 1 && slot < 16 && snaps[slot]) {
                double t0 = wall_now();
                macplus_snap_restore(m, snaps[slot]);
                double ms = (wall_now() - t0) * 1000.0;
                printf("@@ OK %.3fms\n", ms);
            } else {
                printf("@@ ERR\n");
            }
            fflush(stdout);
        } else if (strcmp(cmd, "RUN") == 0) {
            unsigned n = 0;
            if (sscanf(line, "%*s %u", &n) == 1) {
                macplus_run_ticks(m, n);
            }
            printf("@@ OK %.6f %llu\n", macplus_time_sec(m), (unsigned long long)macplus_ticks(m));
            fflush(stdout);
        } else if (strcmp(cmd, "TIME") == 0) {
            printf("@@ %.6f %llu %llu\n", macplus_time_sec(m),
                   (unsigned long long)macplus_ticks(m),
                   (unsigned long long)macplus_cycles(m));
            fflush(stdout);
        } else if (strcmp(cmd, "PEEK") == 0) {
            unsigned addr = 0, len = 0;
            if (sscanf(line, "%*s %x %u", &addr, &len) == 2 && len <= 4096) {
                fputs("@@ ", stdout);
                for (unsigned i = 0; i < len; i++) printf("%02X", macplus_peek8(m, addr + i));
                fputc('\n', stdout); fflush(stdout);
            } else {
                printf("@@ ERR\n"); fflush(stdout);
            }
        } else if (strcmp(cmd, "POKE") == 0) {
            unsigned addr = 0, val = 0;
            if (sscanf(line, "%*s %x %x", &addr, &val) == 2) {
                macplus_poke8(m, addr, (uint8_t)val);
                printf("@@ OK\n");
            } else {
                printf("@@ ERR\n");
            }
            fflush(stdout);
        } else if (strcmp(cmd, "POKEHEX") == 0) {
            unsigned addr = 0;
            char hex[1040];
            if (sscanf(line, "%*s %x %1024s", &addr, hex) == 2) {
                size_t hlen = strlen(hex);
                for (size_t i = 0; i + 1 < hlen; i += 2) {
                    unsigned v = 0;
                    if (sscanf(hex + i, "%2x", &v) == 1) {
                        macplus_poke8(m, addr + (uint32_t)(i / 2), (uint8_t)v);
                    }
                }
                printf("@@ OK\n");
            } else {
                printf("@@ ERR\n");
            }
            fflush(stdout);
        } else if (strcmp(cmd, "FIND") == 0) {
            char hex[130];
            if (sscanf(line, "%*s %128s", hex) == 1) {
                uint8_t pat[64];
                size_t hlen = strlen(hex), plen = hlen / 2;
                if (plen > 0 && plen <= 64) {
                    for (size_t i = 0; i < plen; i++) {
                        unsigned v = 0;
                        sscanf(hex + i * 2, "%2x", &v);
                        pat[i] = (uint8_t)v;
                    }
                    int found = -1;
                    for (uint32_t a = 0; a + plen <= MACPLUS_RAM_SIZE; a++) {
                        if (macplus_peek8(m, a) == pat[0]) {
                            size_t j = 1;
                            while (j < plen && macplus_peek8(m, a + (uint32_t)j) == pat[j]) j++;
                            if (j == plen) { found = (int)a; break; }
                        }
                    }
                    if (found >= 0) printf("@@ %08X\n", (unsigned)found);
                    else printf("@@ NONE\n");
                } else {
                    printf("@@ ERR\n");
                }
            } else {
                printf("@@ ERR\n");
            }
            fflush(stdout);
        } else if (strcmp(cmd, "WAIT32") == 0) {
            unsigned addr = 0, target = 0, max_t = 0;
            if (sscanf(line, "%*s %x %x %u", &addr, &target, &max_t) == 3) {
                unsigned ran = 0;
                uint32_t cur = 0;
                for (;;) {
                    cur = ((uint32_t)macplus_peek8(m, addr) << 24) |
                          ((uint32_t)macplus_peek8(m, addr + 1) << 16) |
                          ((uint32_t)macplus_peek8(m, addr + 2) << 8) |
                          ((uint32_t)macplus_peek8(m, addr + 3));
                    if (cur == target || ran >= max_t) break;
                    macplus_run_ticks(m, 1);
                    ran++;
                }
                if (cur == target) printf("@@ OK %u %08X\n", ran, cur);
                else printf("@@ TIMEOUT %u %08X\n", ran, cur);
            } else {
                printf("@@ ERR\n");
            }
            fflush(stdout);
        } else if (strcmp(cmd, "PROFWAIT") == 0) {
            unsigned addr = 0, target = 0, max_t = 0;
            char outp[sizeof line];
            if (sscanf(line, "%*s %x %x %u %[^\r\n]", &addr, &target, &max_t, outp) == 4) {
                FILE *pf = fopen(outp, "w");
                if (!pf) { printf("@@ ERR\n"); fflush(stdout); continue; }
                unsigned ran = 0;
                uint32_t cur = 0;
                for (;;) {
                    cur = ((uint32_t)macplus_peek8(m, addr) << 24) |
                          ((uint32_t)macplus_peek8(m, addr + 1) << 16) |
                          ((uint32_t)macplus_peek8(m, addr + 2) << 8) |
                          ((uint32_t)macplus_peek8(m, addr + 3));
                    if (cur == target || ran >= max_t) break;
                    /* Sample 8 times per tick (~16k cycles apart) */
                    for (int s = 0; s < 8; s++) {
                        macplus_run_cycles(m, 16320);
                        fprintf(pf, "%08X\n", macplus_pc(m));
                    }
                    ran++;
                }
                fclose(pf);
                if (cur == target) printf("@@ OK %u %08X\n", ran, cur);
                else printf("@@ TIMEOUT %u %08X\n", ran, cur);
            } else {
                printf("@@ ERR\n");
            }
            fflush(stdout);
        } else if (strcmp(cmd, "SNAP") == 0) {
            char path[sizeof line];
            if (sscanf(line, "%*s %[^\r\n]", path) == 1 && macplus_save_pbm(m, path) == 0) {
                printf("@@ OK %08X\n", fb_crc32(macplus_framebuffer(m), MACPLUS_SCREEN_BYTES));
            } else {
                printf("@@ ERR\n");
            }
            fflush(stdout);
        } else if (strcmp(cmd, "KEY") == 0) {
            int code = 0, down = 0;
            if (sscanf(line, "%*s %d %d", &code, &down) == 2) {
                macplus_key_event(m, code, down != 0);
                printf("@@ OK\n");
            } else {
                printf("@@ ERR\n");
            }
            fflush(stdout);
        } else if (strcmp(cmd, "MOUSE") == 0) {
            int x = 0, y = 0;
            if (sscanf(line, "%*s %d %d", &x, &y) == 2) {
                macplus_mouse_pos(m, x, y);
                printf("@@ OK\n");
            } else {
                printf("@@ ERR\n");
            }
            fflush(stdout);
        } else if (strcmp(cmd, "BUTTON") == 0) {
            int down = 0;
            if (sscanf(line, "%*s %d", &down) == 1) {
                macplus_mouse_button(m, down != 0);
                printf("@@ OK\n");
            } else {
                printf("@@ ERR\n");
            }
            fflush(stdout);
        } else {
            printf("@@ ERR unknown\n"); fflush(stdout);
        }
    }
    for (int i = 0; i < 16; i++) macplus_snap_destroy(snaps[i]);
}

int main(int argc, char **argv)
{
    const char *rom_path = NULL;
    const char *disk_paths[MACPLUS_MAX_DRIVES];
    int ndisks = 0;
    const char *snap_path = NULL;
    macplus_core_t core = CORE_JIT;
    macplus_opts_t opts = { 0 };
    opts.clock_scale = 1.0;
    uint32_t run_ticks = 0;
    uint32_t bench_t1 = 0, bench_t2 = 0;
    bool ctl_mode = false;

    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--rom") == 0 && i + 1 < argc) {
            rom_path = argv[++i];
        } else if (strcmp(argv[i], "--disk") == 0 && i + 1 < argc) {
            if (ndisks < MACPLUS_MAX_DRIVES) disk_paths[ndisks++] = argv[++i];
        } else if (strcmp(argv[i], "--core") == 0 && i + 1 < argc) {
            const char *c = argv[++i];
            if (strcmp(c, "interp") == 0) core = CORE_INTERP;
            else if (strcmp(c, "jit") == 0) core = CORE_JIT;
            else { usage(argv[0]); return 1; }
        } else if (strcmp(argv[i], "--ticks") == 0 && i + 1 < argc) {
            run_ticks = (uint32_t)strtoul(argv[++i], NULL, 0);
        } else if (strcmp(argv[i], "--bench") == 0 && i + 2 < argc) {
            bench_t1 = (uint32_t)strtoul(argv[++i], NULL, 0);
            bench_t2 = (uint32_t)strtoul(argv[++i], NULL, 0);
        } else if (strcmp(argv[i], "--snap") == 0 && i + 1 < argc) {
            snap_path = argv[++i];
        } else if (strcmp(argv[i], "--ctl") == 0) {
            ctl_mode = true;
        } else if (strcmp(argv[i], "--relax-slice") == 0) {
            opts.relax_slice = true;
        } else if (strcmp(argv[i], "--no-align-check") == 0) {
            opts.no_align = true;
        } else if (strcmp(argv[i], "--static-cycles") == 0) {
            opts.static_cycles = true;
        } else if (strcmp(argv[i], "--fast-smc") == 0) {
            opts.fast_smc = true;
        } else if (strcmp(argv[i], "--idle-skip") == 0) {
            opts.idle_skip = true;
        } else if (strcmp(argv[i], "--hle") == 0) {
            opts.hle = true;
        } else if (strcmp(argv[i], "--fast") == 0) {
            opts.relax_slice = true;
            opts.no_align = true;
            opts.fast_smc = true;
            opts.idle_skip = true;
            opts.hle = true;
        } else if (strcmp(argv[i], "--clock-scale") == 0 && i + 1 < argc) {
            opts.clock_scale = strtod(argv[++i], NULL);
            if (opts.clock_scale < 0.1 || opts.clock_scale > 10.0) {
                fprintf(stderr, "maxplus: invalid --clock-scale '%s'\n", argv[i]);
                return 1;
            }
        } else {
            usage(argv[0]);
            return 1;
        }
    }

    if (!rom_path) {
        usage(argv[0]);
        return 1;
    }

    macplus_t *m = macplus_create_opts(core, &opts);
    if (!m) {
        fprintf(stderr, "maxplus: macplus_create failed\n");
        return 1;
    }
    if (macplus_load_rom(m, rom_path) != 0) {
        fprintf(stderr, "maxplus: failed to load ROM '%s' (expected 128 KB)\n", rom_path);
        macplus_destroy(m);
        return 1;
    }
    for (int i = 0; i < ndisks; i++) {
        if (macplus_insert_disk(m, disk_paths[i], false) < 0) {
            fprintf(stderr, "maxplus: failed to load disk '%s'\n", disk_paths[i]);
            macplus_destroy(m);
            return 1;
        }
    }
    macplus_reset(m);

    if (ctl_mode) {
        run_ctl(m);
    } else if (bench_t2 > 0) {
        double t0 = wall_now();
        macplus_run_ticks(m, bench_t1);
        double t1 = wall_now();
        macplus_run_ticks(m, bench_t2);
        double t2 = wall_now();
        double emu1 = (double)bench_t1 / MACPLUS_TICK_HZ;
        double emu2 = (double)bench_t2 / MACPLUS_TICK_HZ;
        double dt1 = t1 - t0, dt2 = t2 - t1;
        uint32_t crc = fb_crc32(macplus_framebuffer(m), MACPLUS_SCREEN_BYTES);
        printf("core=%s warmup=%.2fs_emu(%.4fs_wall, %.1fx) bench=%.2fs_emu(%.4fs_wall, %.1fx) fb_crc=%08X\n",
               core == CORE_JIT ? "jit" : "interp",
               emu1, dt1, dt1 > 0 ? emu1 / dt1 : 0.0,
               emu2, dt2, dt2 > 0 ? emu2 / dt2 : 0.0,
               crc);
    } else if (run_ticks > 0) {
        double t0 = wall_now();
        macplus_run_ticks(m, run_ticks);
        double dt = wall_now() - t0;
        double emu = (double)run_ticks / MACPLUS_TICK_HZ;
        uint32_t crc = fb_crc32(macplus_framebuffer(m), MACPLUS_SCREEN_BYTES);
        printf("core=%s ticks=%u emu=%.2fs wall=%.4fs speed=%.1fx fb_crc=%08X\n",
               core == CORE_JIT ? "jit" : "interp",
               run_ticks, emu, dt, dt > 0 ? emu / dt : 0.0, crc);
    }

    if (snap_path) {
        if (macplus_save_pbm(m, snap_path) != 0) {
            fprintf(stderr, "maxplus: failed to write snap '%s'\n", snap_path);
        }
    }

    macplus_destroy(m);
    return 0;
}
