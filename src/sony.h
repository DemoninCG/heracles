#ifndef HERACLES_SONY_H
#define HERACLES_SONY_H

#include <stdint.h>
#include <stdbool.h>
#include "heracles.h"

typedef struct {
    uint8_t *buf;        /* full disk image in host RAM */
    uint32_t buf_size;
    uint32_t data_off;   /* 0 for raw, 84 for DC42 */
    uint32_t data_size;
    uint32_t tag_off;    /* 0 if no tags */
    bool     inserted;
    bool     mounted;
    bool     read_only;
} sony_drive_t;

typedef struct {
    sony_drive_t drives[MACPLUS_MAX_DRIVES];
    uint32_t     mount_callback;
    uint32_t     disk_icon_addr;
    uint32_t     tag_buffer;
    uint16_t     param_addr_hi;
    int          delay_until_next_insert;
} macplus_sony_t;

void sony_init(macplus_sony_t *s);
void sony_destroy(macplus_sony_t *s);
void sony_reset(macplus_sony_t *s);
void sony_patch_rom(macplus_sony_t *s, uint8_t *rom);
int  sony_insert_disk(macplus_sony_t *s, const char *path, bool read_only);
void sony_extn_write16(macplus_sony_t *s, macplus_t *m, unsigned reg, uint16_t data);
bool sony_poll_mount(macplus_sony_t *s, uint32_t *out_pc, uint32_t *out_data);

#endif /* HERACLES_SONY_H */
