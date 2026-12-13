#include "sony.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* Mac Plus ROM patch offsets */
#define ROM_BASE             0x00400000u
#define SONY_DRIVER_BASE     0x00017D30u
#define EXTN_CALLCHECK       0x5B17u
#define EXTN_ID_DISK         1u
#define EXTN_ID_SONY         2u
#define EXTN_CHECKVAL        0x841339E2u

#define SONY_VARS_PTR        0x0134u
#define FIRST_DRV_VARS_OFF   0x004Au
#define EACH_DRV_VARS_SIZE   0x0042u
#define MIN_SONY_VARS_SIZE   0x0310u

/* Drive queue / variables offsets */
#define K_WRITE_PROT         2u
#define K_DISK_IN_PLACE      3u
#define K_INSTALLED          4u
#define K_SIDES              5u
#define K_Q_LINK             6u
#define K_Q_TYPE             10u
#define K_Q_DRIVE_NO         12u
#define K_Q_REF_NUM          14u
#define K_Q_DRV_SZ           18u
#define K_Q_DRV_SZ2          20u
#define K_TWO_SIDE_FMT       18u
#define K_NEW_INTF           19u
#define K_DRIVE_ERRS         20u

/* ParamBlock offsets */
#define K_IO_TRAP            6u
#define K_IO_RESULT          16u
#define K_IO_VREF_NUM        22u
#define K_CS_CODE            26u
#define K_CS_PARAM           28u
#define K_IO_BUFFER          32u
#define K_IO_REQ_COUNT       36u
#define K_IO_ACT_COUNT       40u
#define K_DCTL_POSITION      16u

/* Mac OS error codes */
#define ERR_NO_ERR           0
#define ERR_MISC             (-1)
#define ERR_CONTROL          (-17)
#define ERR_STATUS           (-18)
#define ERR_CLOS             (-24)
#define ERR_EOF              (-39)
#define ERR_WPR              (-44)
#define ERR_OPWR             (-49)
#define ERR_PARAM            (-50)
#define ERR_NSDRV            (-56)
#define ERR_OFFLIN           (-65)

/* Replacement .Sony driver 68k stub (GPL-2, from Mini vMac ROMEMDEV.c) */
static const uint8_t sony_driver_code[] = {
    0x4F, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0xF4, 0x00, 0x18, 0x00, 0x24, 0x00, 0x4A,
    0x00, 0x8A, 0x05, 0x2E, 0x53, 0x6F, 0x6E, 0x79,
    0x48, 0xE7, 0x00, 0xC0, 0x55, 0x4F, 0x3F, 0x3C,
    0x00, 0x01, 0x60, 0x30, 0x48, 0xE7, 0x00, 0xC0,
    0x55, 0x4F, 0x3F, 0x3C, 0x00, 0x02, 0x41, 0xFA,
    0x01, 0xA4, 0x2F, 0x18, 0x20, 0x50, 0x20, 0x8F,
    0x5C, 0x4F, 0x30, 0x1F, 0x4C, 0xDF, 0x03, 0x00,
    0x0C, 0x68, 0x00, 0x01, 0x00, 0x1A, 0x66, 0x1E,
    0x4E, 0x75, 0x48, 0xE7, 0x00, 0xC0, 0x55, 0x4F,
    0x3F, 0x3C, 0x00, 0x03, 0x41, 0xFA, 0x01, 0x7E,
    0x2F, 0x18, 0x20, 0x50, 0x20, 0x8F, 0x5C, 0x4F,
    0x30, 0x1F, 0x4C, 0xDF, 0x03, 0x00, 0x32, 0x28,
    0x00, 0x06, 0x08, 0x01, 0x00, 0x09, 0x67, 0x0C,
    0x4A, 0x40, 0x6F, 0x02, 0x42, 0x40, 0x31, 0x40,
    0x00, 0x10, 0x4E, 0x75, 0x4A, 0x40, 0x6F, 0x04,
    0x42, 0x40, 0x4E, 0x75, 0x2F, 0x38, 0x08, 0xFC,
    0x4E, 0x75, 0x48, 0xE7, 0x00, 0xC0, 0x55, 0x4F,
    0x3F, 0x3C, 0x00, 0x04, 0x41, 0xFA, 0x01, 0x3E,
    0x2F, 0x18, 0x20, 0x50, 0x20, 0x8F, 0x5C, 0x4F,
    0x30, 0x1F, 0x4C, 0xDF, 0x03, 0x00, 0x4E, 0x75,
    0x48, 0xE7, 0xE0, 0xC0, 0x20, 0x2F, 0x00, 0x14,
    0x59, 0x4F, 0x2F, 0x00, 0x55, 0x4F, 0x3F, 0x3C,
    0x00, 0x08, 0x41, 0xFA, 0x01, 0x18, 0x2F, 0x18,
    0x20, 0x50, 0x20, 0x8F, 0x5C, 0x4F, 0x32, 0x1F,
    0x58, 0x4F, 0x20, 0x1F, 0x4A, 0x41, 0x66, 0x06,
    0x30, 0x7C, 0x00, 0x07, 0xA0, 0x2F, 0x4C, 0xDF,
    0x03, 0x07, 0x58, 0x4F, 0x4E, 0x73, 0x21, 0x40,
    0x00, 0x06, 0x43, 0xF8, 0x03, 0x08, 0x4E, 0xF9,
    0x00, 0x40, 0x0B, 0x20, 0x31, 0x78, 0x0E, 0x19,
    0x00, 0x0A, 0x4E, 0x75, 0x48, 0xE7, 0x1F, 0x18,
    0x48, 0xE7, 0x00, 0xC0, 0x5D, 0x4F, 0x3F, 0x3C,
    0x00, 0x05, 0x41, 0xFA, 0x00, 0xD0, 0x2F, 0x18,
    0x20, 0x50, 0x20, 0x8F, 0x5C, 0x4F, 0x30, 0x1F,
    0x2E, 0x1F, 0x0C, 0x40, 0xFF, 0xCF, 0x66, 0x06,
    0x42, 0x40, 0x60, 0x00, 0x00, 0xA8, 0x4A, 0x40,
    0x66, 0x00, 0x00, 0xA2, 0x20, 0x07, 0xA7, 0x1E,
    0x28, 0x48, 0x20, 0x0C, 0x67, 0x00, 0x00, 0xA0,
    0x9E, 0xFC, 0x00, 0x10, 0x2F, 0x0C, 0x2F, 0x07,
    0x55, 0x4F, 0x3F, 0x3C, 0x00, 0x06, 0x41, 0xFA,
    0x00, 0x94, 0x2F, 0x18, 0x20, 0x50, 0x20, 0x8F,
    0x5C, 0x4F, 0x30, 0x1F, 0x50, 0x4F, 0x2E, 0x1F,
    0x76, 0x00, 0x36, 0x1F, 0x38, 0x1F, 0x3C, 0x1F,
    0x3A, 0x1F, 0x26, 0x5F, 0x4A, 0x40, 0x66, 0x64,
    0x41, 0xEC, 0x00, 0x30, 0x43, 0xFA, 0xFF, 0x86,
    0x31, 0x7C, 0x00, 0x01, 0x00, 0x04, 0x21, 0x49,
    0x00, 0x06, 0x31, 0x78, 0x0E, 0x19, 0x00, 0x0A,
    0xA0, 0x33, 0x20, 0x0B, 0x67, 0x0E, 0x41, 0xFA,
    0xFF, 0x72, 0x27, 0x48, 0x00, 0x06, 0x20, 0x4B,
    0xA0, 0x58, 0x60, 0x1A, 0x41, 0xFA, 0xFF, 0x50,
    0x30, 0x3C, 0xA0, 0x4E, 0xA0, 0x47, 0x60, 0x0E,
    0x20, 0x47, 0x30, 0x06, 0x48, 0x40, 0x30, 0x05,
    0xA0, 0x4E, 0xDE, 0x83, 0x52, 0x46, 0x51, 0xCC,
    0xFF, 0xF0, 0x48, 0x7A, 0xFE, 0xFC, 0x55, 0x4F,
    0x3F, 0x3C, 0x00, 0x07, 0x41, 0xFA, 0x00, 0x1E,
    0x2F, 0x18, 0x20, 0x50, 0x20, 0x8F, 0x5C, 0x4F,
    0x30, 0x1F, 0x58, 0x4F, 0x4C, 0xDF, 0x03, 0x00,
    0x4C, 0xDF, 0x18, 0xF8, 0x4E, 0x75, 0x30, 0x3C,
    0xFF, 0xFF, 0x60, 0xF0
};

static const uint8_t disk_icon_data[258] = { 0 }; /* 32x32 icon + 32x32 mask + empty pascal str */

static void wr_be16(uint8_t *p, uint16_t v)
{
    p[0] = (uint8_t)(v >> 8);
    p[1] = (uint8_t)(v & 0xFFu);
}

static void wr_be32(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)(v >> 24);
    p[1] = (uint8_t)(v >> 16);
    p[2] = (uint8_t)(v >> 8);
    p[3] = (uint8_t)(v & 0xFFu);
}

static uint32_t rd_be32(const uint8_t *p)
{
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
}

void sony_init(macplus_sony_t *s)
{
    memset(s, 0, sizeof(*s));
    s->param_addr_hi = 0xFFFFu;
}

void sony_destroy(macplus_sony_t *s)
{
    for (int i = 0; i < MACPLUS_MAX_DRIVES; i++) {
        free(s->drives[i].buf);
        s->drives[i].buf = NULL;
    }
}

void sony_reset(macplus_sony_t *s)
{
    s->mount_callback = 0;
    s->tag_buffer = 0;
    s->param_addr_hi = 0xFFFFu;
    s->delay_until_next_insert = 0;
    for (int i = 0; i < MACPLUS_MAX_DRIVES; i++) {
        s->drives[i].mounted = false;
    }
}

void sony_patch_rom(macplus_sony_t *s, uint8_t *rom)
{
    /* Skip ROM checksum */
    wr_be16(rom + 0x0D7A, 0x6022);
    /* Shorten RAM test */
    wr_be16(rom + 3728, 0x4E71);
    wr_be16(rom + 3752, 0x4E71);

    /* Install replacement .Sony driver */
    uint8_t *pto = rom + SONY_DRIVER_BASE;
    memcpy(pto, sony_driver_code, sizeof(sony_driver_code));
    pto += sizeof(sony_driver_code);
    wr_be16(pto, EXTN_CALLCHECK); pto += 2;
    wr_be16(pto, EXTN_ID_SONY);   pto += 2;
    wr_be32(pto, MACPLUS_EXTN_BASE); pto += 4;

    s->disk_icon_addr = (uint32_t)(pto - rom) + ROM_BASE;
    memcpy(pto, disk_icon_data, sizeof(disk_icon_data));
}

int sony_insert_disk(macplus_sony_t *s, const char *path, bool read_only)
{
    int slot = -1;
    for (int i = 0; i < MACPLUS_MAX_DRIVES; i++) {
        if (!s->drives[i].inserted) { slot = i; break; }
    }
    if (slot < 0) return -1;

    FILE *f = fopen(path, "rb");
    if (!f) return -1;
    fseek(f, 0, SEEK_END);
    long sz = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (sz <= 0 || sz > 64 * 1024 * 1024) { fclose(f); return -1; }

    uint8_t *buf = (uint8_t *)malloc((size_t)sz);
    if (!buf) { fclose(f); return -1; }
    if (fread(buf, 1, (size_t)sz, f) != (size_t)sz) {
        free(buf); fclose(f); return -1;
    }
    fclose(f);

    sony_drive_t *d = &s->drives[slot];
    d->buf = buf;
    d->buf_size = (uint32_t)sz;
    d->data_off = 0;
    d->data_size = (uint32_t)sz;
    d->tag_off = 0;

    /* Detect DiskCopy 4.2 header (84 bytes, private magic 0x0100 at offset 82) */
    if (sz >= 84 && buf[82] == 0x01 && buf[83] == 0x00) {
        uint32_t dsz = rd_be32(buf + 64);
        uint32_t tsz = rd_be32(buf + 68);
        if (84u + dsz + tsz == (uint32_t)sz) {
            d->data_off = 84;
            d->data_size = dsz;
            d->tag_off = tsz ? (84u + dsz) : 0;
        }
    }

    d->inserted = true;
    d->mounted = false;
    d->read_only = read_only;
    return slot;
}

static uint32_t drv_vars_loc(macplus_t *m, uint32_t drv)
{
    if (drv >= MACPLUS_MAX_DRIVES) return 0;
    uint32_t base = macplus_vm_rd32(m, SONY_VARS_PTR);
    return base + FIRST_DRV_VARS_OFF + EACH_DRV_VARS_SIZE * drv;
}

static int16_t drive_transfer(macplus_sony_t *s, macplus_t *m, bool is_wr,
                              uint32_t buf_addr, uint32_t drv,
                              uint32_t start, uint32_t count, uint32_t *act_out)
{
    if (act_out) *act_out = 0;
    if (drv >= MACPLUS_MAX_DRIVES) return ERR_NSDRV;
    sony_drive_t *d = &s->drives[drv];
    if (!d->mounted) return ERR_OFFLIN;
    if (is_wr && d->read_only) return ERR_WPR;
    if (start > d->data_size) return ERR_EOF;

    bool hit_eof = false;
    uint32_t len = d->data_size - start;
    if (len >= count) {
        len = count;
    } else {
        hit_eof = true;
    }

    uint8_t *img = d->buf + d->data_off + start;
    if (is_wr) {
        for (uint32_t i = 0; i < len; i++) {
            img[i] = macplus_vm_rd8(m, buf_addr + i);
        }
    } else {
        for (uint32_t i = 0; i < len; i++) {
            macplus_vm_wr8(m, buf_addr + i, img[i]);
        }
    }
    if (act_out) *act_out = len;
    return hit_eof ? ERR_EOF : ERR_NO_ERR;
}

static void handle_extn_sony(macplus_sony_t *s, macplus_t *m, uint32_t p)
{
    uint16_t cmd = macplus_vm_rd16(m, p + 4);
    int16_t res = ERR_CONTROL;

    switch (cmd) {
    case 0: /* Version */
        macplus_vm_wr16(m, p + 8, 0);
        res = ERR_NO_ERR;
        break;
    case 1: /* Prime (read/write) */
    {
        uint32_t pb = macplus_vm_rd32(m, p + 8);
        uint32_t dce = macplus_vm_rd32(m, p + 12);
        uint32_t drv = (uint32_t)(macplus_vm_rd16(m, pb + K_IO_VREF_NUM) - 1);
        uint16_t trap = macplus_vm_rd16(m, pb + K_IO_TRAP);
        uint32_t dvl = drv_vars_loc(m, drv);
        uint32_t act = 0;

        if (!dvl) {
            res = ERR_NSDRV;
        } else if ((trap & 0xF0FEu) != 0xA002u) {
            res = ERR_CONTROL;
        } else {
            bool is_wr = (trap & 1u) != 0;
            uint8_t in_place = macplus_vm_rd8(m, dvl + K_DISK_IN_PLACE);
            if (in_place == 1) {
                macplus_vm_wr8(m, dvl + K_DISK_IN_PLACE, 2);
                in_place = 2;
            }
            if (in_place != 2) {
                res = ERR_OFFLIN;
            } else {
                uint32_t start = macplus_vm_rd32(m, dce + K_DCTL_POSITION);
                uint32_t count = macplus_vm_rd32(m, pb + K_IO_REQ_COUNT);
                if ((start & 0x1FFu) || (count & 0x1FFu)) {
                    res = ERR_PARAM;
                } else if (is_wr && macplus_vm_rd8(m, dvl + K_WRITE_PROT) != 0) {
                    res = ERR_WPR;
                } else {
                    uint32_t buf_a = macplus_vm_rd32(m, pb + K_IO_BUFFER);
                    res = drive_transfer(s, m, is_wr, buf_a, drv, start, count, &act);
                    macplus_vm_wr32(m, dce + K_DCTL_POSITION, start + act);
                }
            }
        }
        macplus_vm_wr16(m, pb + K_IO_RESULT, (uint16_t)res);
        macplus_vm_wr32(m, pb + K_IO_ACT_COUNT, act);
        if (res != ERR_NO_ERR) macplus_vm_wr16(m, 0x0142, (uint16_t)res);
        break;
    }
    case 2: /* Control */
    {
        uint32_t pb = macplus_vm_rd32(m, p + 8);
        uint16_t cs = macplus_vm_rd16(m, pb + K_CS_CODE);
        if (cs == 1) {
            res = ERR_MISC;
        } else if (cs == 8) { /* SetTagBuffer */
            s->tag_buffer = macplus_vm_rd32(m, pb + K_CS_PARAM);
            res = ERR_NO_ERR;
        } else if (cs == 9) { /* TrackCacheControl */
            res = ERR_NO_ERR;
        } else {
            uint32_t drv = (uint32_t)(macplus_vm_rd16(m, pb + K_IO_VREF_NUM) - 1);
            uint32_t dvl = drv_vars_loc(m, drv);
            if (!dvl) {
                res = ERR_NSDRV;
            } else if (macplus_vm_rd8(m, dvl + K_DISK_IN_PLACE) == 0) {
                res = ERR_OFFLIN;
            } else {
                switch (cs) {
                case 5: /* Verify */
                case 6: /* Format */
                    res = ERR_NO_ERR;
                    break;
                case 7: /* Eject */
                    macplus_vm_wr8(m, dvl + K_WRITE_PROT, 0);
                    macplus_vm_wr8(m, dvl + K_DISK_IN_PLACE, 0);
                    macplus_vm_wr16(m, dvl + K_Q_REF_NUM, 0xFFFB);
                    s->drives[drv].mounted = false;
                    s->drives[drv].inserted = false;
                    res = ERR_NO_ERR;
                    break;
                case 21: /* DriveIcon */
                    if (macplus_vm_rd16(m, dvl + K_Q_TYPE) != 0) {
                        macplus_vm_wr32(m, pb + K_CS_PARAM, s->disk_icon_addr);
                        res = ERR_NO_ERR;
                    } else {
                        res = ERR_CONTROL;
                    }
                    break;
                default:
                    res = ERR_CONTROL;
                    break;
                }
            }
        }
        if (res != ERR_NO_ERR) macplus_vm_wr16(m, 0x0142, (uint16_t)res);
        break;
    }
    case 3: /* Status */
    {
        uint32_t pb = macplus_vm_rd32(m, p + 8);
        uint16_t cs = macplus_vm_rd16(m, pb + K_CS_CODE);
        if (cs == 8) { /* DriveStatus */
            uint32_t drv = (uint32_t)(macplus_vm_rd16(m, pb + K_IO_VREF_NUM) - 1);
            uint32_t src = drv_vars_loc(m, drv);
            if (!src) {
                res = ERR_NSDRV;
            } else {
                if (s->delay_until_next_insert > 4) s->delay_until_next_insert = 4;
                for (uint32_t i = 0; i < 22; i++) {
                    macplus_vm_wr8(m, pb + K_CS_PARAM + i, macplus_vm_rd8(m, src + i));
                }
                res = ERR_NO_ERR;
            }
        } else {
            res = ERR_STATUS;
        }
        if (res != ERR_NO_ERR) macplus_vm_wr16(m, 0x0142, (uint16_t)res);
        break;
    }
    case 4: /* Close */
        res = ERR_CLOS;
        break;
    case 5: /* OpenA */
        if (s->mount_callback != 0) {
            res = ERR_OPWR;
        } else {
            uint32_t l = FIRST_DRV_VARS_OFF + EACH_DRV_VARS_SIZE * MACPLUS_MAX_DRIVES;
            if (l < MIN_SONY_VARS_SIZE) l = MIN_SONY_VARS_SIZE;
            macplus_vm_wr32(m, p + 8, l);
            res = ERR_NO_ERR;
        }
        break;
    case 6: /* OpenB */
    {
        uint32_t sv = macplus_vm_rd32(m, p + 12);
        uint32_t dce = macplus_vm_rd32(m, p + 36);

        macplus_vm_wr32(m, sv + 16, EXTN_CHECKVAL);
        macplus_vm_wr32(m, sv + 20, MACPLUS_EXTN_BASE);
        macplus_vm_wr16(m, sv + 24, MACPLUS_MAX_DRIVES);
        macplus_vm_wr16(m, sv + 26, EXTN_ID_DISK);
        macplus_vm_wr32(m, SONY_VARS_PTR, sv);

        for (uint32_t i = 0; i < MACPLUS_MAX_DRIVES; i++) {
            uint32_t dvl = drv_vars_loc(m, i);
            macplus_vm_wr8(m, dvl + K_DISK_IN_PLACE, 0);
            macplus_vm_wr8(m, dvl + K_INSTALLED, 1);
            macplus_vm_wr8(m, dvl + K_SIDES, 0xFF);
            macplus_vm_wr16(m, dvl + K_Q_DRIVE_NO, (uint16_t)(i + 1));
            macplus_vm_wr16(m, dvl + K_Q_REF_NUM, 0xFFFB);
        }

        uint32_t utable = macplus_vm_rd32(m, 0x011C);
        macplus_vm_wr32(m, utable + 4, macplus_vm_rd32(m, utable + 16));
        macplus_vm_wr8(m, dce + 7, 1);

        macplus_vm_wr32(m, p + 16, sv + FIRST_DRV_VARS_OFF + K_Q_LINK);
        macplus_vm_wr16(m, p + 20, EACH_DRV_VARS_SIZE);
        macplus_vm_wr16(m, p + 22, MACPLUS_MAX_DRIVES);
        macplus_vm_wr16(m, p + 24, 1);
        macplus_vm_wr16(m, p + 26, 0xFFFB);
        macplus_vm_wr32(m, p + 28, sv + 28);
        s->tag_buffer = 0;
        res = ERR_NO_ERR;
        break;
    }
    case 7: /* OpenC */
        s->mount_callback = macplus_vm_rd32(m, p + 8);
        res = ERR_NO_ERR;
        break;
    case 8: /* Mount */
    {
        uint32_t data = macplus_vm_rd32(m, p + 8);
        uint32_t i = data & 0xFFFFu;
        uint32_t dvl = drv_vars_loc(m, i);
        if (!dvl) {
            res = ERR_NSDRV;
        } else if (macplus_vm_rd8(m, dvl + K_DISK_IN_PLACE) == 0) {
            uint32_t blocks = s->drives[i].data_size >> 9;
            if (blocks == 800 || blocks == 1600) {
                macplus_vm_wr8(m, dvl + K_TWO_SIDE_FMT, (blocks == 800) ? 0x00 : 0xFF);
                macplus_vm_wr8(m, dvl + K_NEW_INTF, 0xFF);
                macplus_vm_wr16(m, dvl + K_Q_TYPE, 0);
                macplus_vm_wr16(m, dvl + K_DRIVE_ERRS, 0);
            } else {
                macplus_vm_wr16(m, dvl + K_Q_REF_NUM, 0xFFFE);
                macplus_vm_wr16(m, dvl + K_Q_TYPE, 1);
                macplus_vm_wr16(m, dvl + K_Q_DRV_SZ, (uint16_t)(blocks & 0xFFFFu));
                macplus_vm_wr16(m, dvl + K_Q_DRV_SZ2, (uint16_t)(blocks >> 16));
            }
            macplus_vm_wr8(m, dvl + K_WRITE_PROT, (uint8_t)(data >> 16));
            macplus_vm_wr8(m, dvl + K_DISK_IN_PLACE, 1);
            macplus_vm_wr32(m, p + 12, i + 1);
            res = ERR_NO_ERR;
        } else {
            res = ERR_MISC;
        }
        break;
    }
    }

    macplus_vm_wr16(m, p + 6, (uint16_t)res);
}

void sony_extn_write16(macplus_sony_t *s, macplus_t *m, unsigned reg, uint16_t data)
{
    if (reg == 0) {
        s->param_addr_hi = data;
    } else if (reg == 1) {
        uint32_t p = ((uint32_t)s->param_addr_hi << 16) | data;
        s->param_addr_hi = 0xFFFFu;
        if (macplus_vm_rd16(m, p + 0) == EXTN_CALLCHECK) {
            macplus_vm_wr16(m, p + 0, 0);
            uint16_t extn = macplus_vm_rd16(m, p + 2);
            if (extn == EXTN_ID_SONY) {
                handle_extn_sony(s, m, p);
            } else {
                macplus_vm_wr16(m, p + 6, (uint16_t)ERR_CONTROL);
            }
        }
    }
}

bool sony_poll_mount(macplus_sony_t *s, uint32_t *out_pc, uint32_t *out_data)
{
    if (s->delay_until_next_insert > 0) {
        s->delay_until_next_insert--;
        return false;
    }
    if (s->mount_callback == 0) return false;
    for (int i = 0; i < MACPLUS_MAX_DRIVES; i++) {
        if (s->drives[i].inserted && !s->drives[i].mounted) {
            s->drives[i].mounted = true;
            uint32_t data = (uint32_t)i;
            if (s->drives[i].read_only) data |= (0x00FFu << 16);
            *out_pc = s->mount_callback;
            *out_data = data;
            s->delay_until_next_insert = 240;
            return true;
        }
    }
    return false;
}
