#pragma GCC optimize ("Os")
#include <Quickdraw.h>
#include <Fonts.h>
#include <Windows.h>
#include <Menus.h>
#include <Events.h>
#include <TextEdit.h>
#include <Dialogs.h>
#include <Memory.h>
#include <LowMem.h>
#include <OSUtils.h>
#include <ToolUtils.h>
#include <Devices.h>
#include <SegLoad.h>

#include <string.h>

#include "../engine/board.h"
#include "../engine/movegen.h"
#include "../engine/eval.h"
#include "../engine/tt.h"
#include "../engine/book.h"
#include "../engine/search.h"
#include "mailbox.h"

/* ---- Globals ---- */
static Board g_board;
static WindowPtr g_win = NULL;
static int g_flipped = 0;
static int g_sel_sq = -1;       /* selected 0x88 square, or -1 */

/* Time control presets */
#define TC_FIXED_1   0
#define TC_FIXED_3   1
#define TC_FIXED_5   2
#define TC_FIXED_15  3
#define TC_FIXED_30  4
#define TC_GAME_15M  5
#define TC_40_IN_2H  6
#define TC_COUNT     7

static int g_tc_mode = TC_FIXED_3;
static uint32_t g_clk_rem_ticks[2] = { 900u * 60u, 900u * 60u };
static int g_clk_moves_done[2] = { 0, 0 };
static int g_thinking = 0;
static int g_abort_req = 0;
static int g_human_side = WHITE;

/* Optional pondering ("Permanent Brain"): strictly OFF by default and disabled in mailbox mode */
static int      g_ponder_enabled = 0;
static HMove    g_ponder_move = MV_NONE;
static int      g_ponder_done = 0;
static uint32_t g_ponder_resume_tick = 0;
static char     g_ponder_move_str[8] = "";

/* Last search telemetry */
static int      g_last_depth = 0;
static Score    g_last_score = 0;
static uint32_t g_last_nodes = 0;
static uint32_t g_last_ticks = 0;
static char     g_last_move_str[12] = "-";
static char     g_status_str[48] = "Ready (White to move)";

/* RAM Mailbox for Max Plus headless evaluation (volatile so compiler keeps accesses) */
volatile HeraclesMailbox g_mailbox = {
    { 0, 'R', 'C', '1', 'M', 'A', 'I', 'L' },
    1,
    MB_CMD_IDLE,
    MB_ST_READY,
    0, 0, 0, 0,
    0, 0, 0, 0, 0, 0,
    "", "", { 0 }
};

/* Layout constants for 512x342 Mac Plus screen */
#define WIN_LEFT    8
#define WIN_TOP     40
#define WIN_W       496
#define WIN_H       294

#define BRD_X       24
#define BRD_Y       12
#define SQ_SZ       32
#define BRD_SZ      (SQ_SZ * 8)

#define PANEL_X     (BRD_X + BRD_SZ + 16)
#define STATUS_Y    68
#define BTN_Y       178
#define BTN_W       88
#define BTN_H       20
#define BTN_COL2    (PANEL_X + BTN_W + 8)
#define BTN_ROW_DY  28

/* Menu IDs */
#define M_APPLE     128
#define M_FILE      129
#define M_ENGINE    130

/* Engine menu items */
#define MI_MOVE_NOW 1
#define MI_FLIP     2
#define MI_BOOK     3
#define MI_PONDER   4
#define MI_TC_BASE  6

/* Native 1:1 28x28 classic Macintosh Staunton chess piece bitmaps (no CopyBits scaling) */
static const uint32_t GLYPH_BODY[7][28] = {
    { 0 }, /* PT_NONE */
    /* Pawn */
    {
        0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u,
        0x00000000u, 0x00000000u, 0x000F0000u, 0x003FC000u,
        0x007FE000u, 0x007FE000u, 0x007FE000u, 0x007FE000u,
        0x003FC000u, 0x007FE000u, 0x00FFF000u, 0x007FE000u,
        0x003FC000u, 0x003FC000u, 0x007FE000u, 0x007FE000u,
        0x00FFF000u, 0x01FFF800u, 0x03FFFC00u, 0x03FFFC00u,
        0x03FFFC00u, 0x03FFFC00u, 0x00000000u, 0x00000000u
    },
    /* Knight */
    {
        0x00000000u, 0x00000000u, 0x000D8000u, 0x001FC000u,
        0x003FF000u, 0x007FF800u, 0x00FFFC00u, 0x01FFFE00u,
        0x03FFFE00u, 0x07FFFF00u, 0x0FFFFF00u, 0x0FFFFF00u,
        0x0FFFFF00u, 0x07FFFE00u, 0x001FFE00u, 0x003FFE00u,
        0x007FFC00u, 0x00FFFC00u, 0x00FFFC00u, 0x01FFFC00u,
        0x01FFFC00u, 0x03FFFE00u, 0x07FFFF00u, 0x07FFFF00u,
        0x07FFFF00u, 0x07FFFF00u, 0x00000000u, 0x00000000u
    },
    /* Bishop */
    {
        0x00000000u, 0x00060000u, 0x000F0000u, 0x00060000u,
        0x001F8000u, 0x007FE000u, 0x00FFF000u, 0x01FFF800u,
        0x01FFF800u, 0x03FFFC00u, 0x03FFFC00u, 0x03FFFC00u,
        0x01FFF800u, 0x00FFF000u, 0x007FE000u, 0x00FFF000u,
        0x007FE000u, 0x007FE000u, 0x007FE000u, 0x00FFF000u,
        0x01FFF800u, 0x03FFFC00u, 0x07FFFE00u, 0x07FFFE00u,
        0x07FFFE00u, 0x07FFFE00u, 0x00000000u, 0x00000000u
    },
    /* Rook */
    {
        0x00000000u, 0x00000000u, 0x00000000u, 0x03CF3C00u,
        0x03CF3C00u, 0x03FFFC00u, 0x03FFFC00u, 0x03FFFC00u,
        0x01FFF800u, 0x00FFF000u, 0x007FE000u, 0x007FE000u,
        0x007FE000u, 0x007FE000u, 0x007FE000u, 0x007FE000u,
        0x007FE000u, 0x007FE000u, 0x00FFF000u, 0x01FFF800u,
        0x01FFF800u, 0x03FFFC00u, 0x07FFFE00u, 0x07FFFE00u,
        0x07FFFE00u, 0x07FFFE00u, 0x00000000u, 0x00000000u
    },
    /* Queen */
    {
        0x00000000u, 0x00060000u, 0x018F1800u, 0x33C63CC0u,
        0x798F19E0u, 0x31CF38C0u, 0x1DEF7B80u, 0x1FEF7F80u,
        0x0FFFFF00u, 0x0FFFFF00u, 0x07FFFE00u, 0x07FFFE00u,
        0x03FFFC00u, 0x03FFFC00u, 0x01FFF800u, 0x01FFF800u,
        0x00FFF000u, 0x00FFF000u, 0x01FFF800u, 0x01FFF800u,
        0x03FFFC00u, 0x07FFFE00u, 0x07FFFE00u, 0x0FFFFF00u,
        0x0FFFFF00u, 0x0FFFFF00u, 0x00000000u, 0x00000000u
    },
    /* King */
    {
        0x00060000u, 0x000F0000u, 0x003FC000u, 0x003FC000u,
        0x003FC000u, 0x000F0000u, 0x01FFF800u, 0x07FFFE00u,
        0x0FFFFF00u, 0x1FFFFF80u, 0x1FFFFF80u, 0x1FFFFF80u,
        0x0FFFFF00u, 0x07FFFE00u, 0x03FFFC00u, 0x03FFFC00u,
        0x01FFF800u, 0x01FFF800u, 0x00FFF000u, 0x01FFF800u,
        0x03FFFC00u, 0x07FFFE00u, 0x07FFFE00u, 0x0FFFFF00u,
        0x0FFFFF00u, 0x0FFFFF00u, 0x00000000u, 0x00000000u
    },
};

static const uint32_t GLYPH_WHITE[7][28] = {
    { 0 }, /* PT_NONE */
    /* Pawn */
    {
        0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u,
        0x00000000u, 0x00000000u, 0x00000000u, 0x000F0000u,
        0x003FC000u, 0x003FC000u, 0x003FC000u, 0x003FC000u,
        0x000F0000u, 0x00000000u, 0x007FE000u, 0x00000000u,
        0x001F8000u, 0x001F8000u, 0x003FC000u, 0x003FC000u,
        0x007FE000u, 0x00C03000u, 0x01FFF800u, 0x01000800u,
        0x01FFF800u, 0x00000000u, 0x00000000u, 0x00000000u
    },
    /* Knight */
    {
        0x00000000u, 0x00000000u, 0x00000000u, 0x000D8000u,
        0x001FC000u, 0x003F7000u, 0x006FD800u, 0x00CFDC00u,
        0x01FFEC00u, 0x03FFEE00u, 0x07FFF600u, 0x07FBF600u,
        0x06F7EE00u, 0x000FEC00u, 0x000FEC00u, 0x001FDC00u,
        0x003FD800u, 0x007FD800u, 0x007FD800u, 0x00FFF800u,
        0x00800800u, 0x01FFFC00u, 0x00000000u, 0x03FFFE00u,
        0x03FFFE00u, 0x00000000u, 0x00000000u, 0x00000000u
    },
    /* Bishop */
    {
        0x00000000u, 0x00000000u, 0x00060000u, 0x00000000u,
        0x00060000u, 0x001F8000u, 0x007FE000u, 0x00FF7000u,
        0x00FEF000u, 0x01FDF800u, 0x01FBF800u, 0x01FFF800u,
        0x00FFF000u, 0x007FE000u, 0x00000000u, 0x007FE000u,
        0x00000000u, 0x003FC000u, 0x003FC000u, 0x007FE000u,
        0x00FFF000u, 0x01801800u, 0x01FFF800u, 0x02000400u,
        0x03FFFC00u, 0x00000000u, 0x00000000u, 0x00000000u
    },
    /* Rook */
    {
        0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u,
        0x01861800u, 0x01861800u, 0x01FFF800u, 0x01000800u,
        0x00FFF000u, 0x00000000u, 0x003FC000u, 0x003FC000u,
        0x003FC000u, 0x003FC000u, 0x003FC000u, 0x003FC000u,
        0x003FC000u, 0x003FC000u, 0x00000000u, 0x00FFF000u,
        0x00801000u, 0x01FFF800u, 0x00000000u, 0x03FFFC00u,
        0x03FFFC00u, 0x00000000u, 0x00000000u, 0x00000000u
    },
    /* Queen */
    {
        0x00000000u, 0x00000000u, 0x00060000u, 0x01801800u,
        0x300600C0u, 0x00861000u, 0x08C63100u, 0x0CC63300u,
        0x07C63E00u, 0x07FFFE00u, 0x03FFFC00u, 0x03FFFC00u,
        0x01FFF800u, 0x01801800u, 0x00FFF000u, 0x00000000u,
        0x007FE000u, 0x007FE000u, 0x00FFF000u, 0x00FFF000u,
        0x01801800u, 0x03FFFC00u, 0x02000400u, 0x07FFFE00u,
        0x07FFFE00u, 0x00000000u, 0x00000000u, 0x00000000u
    },
    /* King */
    {
        0x00000000u, 0x00060000u, 0x00060000u, 0x001F8000u,
        0x00060000u, 0x00060000u, 0x00000000u, 0x01F6F800u,
        0x07F6FE00u, 0x0FF6FF00u, 0x0FF6FF00u, 0x0FF6FF00u,
        0x07F6FE00u, 0x03F6FC00u, 0x01F9F800u, 0x00000000u,
        0x00FFF000u, 0x00000000u, 0x007FE000u, 0x00FFF000u,
        0x01801800u, 0x03FFFC00u, 0x02000400u, 0x07FFFE00u,
        0x07FFFE00u, 0x00000000u, 0x00000000u, 0x00000000u
    },
};

static const uint32_t GLYPH_BLACK[7][28] = {
    { 0 }, /* PT_NONE */
    /* Pawn */
    {
        0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u,
        0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u,
        0x00000000u, 0x00180000u, 0x00100000u, 0x00000000u,
        0x00000000u, 0x000F0000u, 0x00000000u, 0x000F0000u,
        0x00000000u, 0x00080000u, 0x00080000u, 0x00000000u,
        0x00000000u, 0x003FC000u, 0x00000000u, 0x00FFF000u,
        0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u
    },
    /* Knight */
    {
        0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u,
        0x00000000u, 0x00008000u, 0x00102000u, 0x00202000u,
        0x00001000u, 0x00001000u, 0x01000800u, 0x00040800u,
        0x01001000u, 0x00E01000u, 0x00001000u, 0x00042000u,
        0x00082000u, 0x00102000u, 0x00002000u, 0x00000000u,
        0x007FF000u, 0x00000000u, 0x01FFFC00u, 0x00000000u,
        0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u
    },
    /* Bishop */
    {
        0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u,
        0x00000000u, 0x00000000u, 0x00000000u, 0x00008000u,
        0x00210000u, 0x00420000u, 0x00440000u, 0x00400000u,
        0x00000000u, 0x00000000u, 0x003FC000u, 0x00000000u,
        0x001F8000u, 0x00000000u, 0x00100000u, 0x00100000u,
        0x00000000u, 0x007FE000u, 0x00000000u, 0x01FFF800u,
        0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u
    },
    /* Rook */
    {
        0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u,
        0x00000000u, 0x00000000u, 0x00000000u, 0x00FFF000u,
        0x00000000u, 0x003FC000u, 0x00000000u, 0x00100000u,
        0x00100000u, 0x00100000u, 0x00100000u, 0x00100000u,
        0x00100000u, 0x00000000u, 0x003FC000u, 0x00000000u,
        0x007FE000u, 0x00000000u, 0x01FFF800u, 0x00000000u,
        0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u
    },
    /* Queen */
    {
        0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u,
        0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u,
        0x00000000u, 0x00000000u, 0x00800000u, 0x00800000u,
        0x00000000u, 0x007FE000u, 0x00000000u, 0x007FE000u,
        0x00000000u, 0x00200000u, 0x00200000u, 0x00000000u,
        0x007FE000u, 0x00000000u, 0x01FFF800u, 0x00000000u,
        0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u
    },
    /* King */
    {
        0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u,
        0x00000000u, 0x00000000u, 0x000F0000u, 0x00090000u,
        0x00090000u, 0x02090000u, 0x02090000u, 0x02090000u,
        0x00090000u, 0x00090000u, 0x00060000u, 0x00FFF000u,
        0x00000000u, 0x007FE000u, 0x00000000u, 0x00200000u,
        0x007FE000u, 0x00000000u, 0x01FFF800u, 0x00000000u,
        0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u
    },
};

/* Computed at startup: 1-pixel 4-connected white halo around GLYPH_BODY for crisp contrast */
static uint32_t g_glyph_halo[7][28];

/* Crisp 7x9 classic Macintosh Chicago-proportioned board coordinates ('A'-'H', '1'-'8') */
static const uint16_t COORD_GLYPH[16][9] = {
    { 0x3800u, 0x6C00u, 0xC600u, 0xC600u, 0xC600u, 0xFE00u, 0xC600u, 0xC600u, 0xC600u }, /* 'A' */
    { 0xFC00u, 0xC600u, 0xC600u, 0xC600u, 0xFC00u, 0xC600u, 0xC600u, 0xC600u, 0xFC00u }, /* 'B' */
    { 0x7C00u, 0xC600u, 0xC000u, 0xC000u, 0xC000u, 0xC000u, 0xC000u, 0xC600u, 0x7C00u }, /* 'C' */
    { 0xF800u, 0xCC00u, 0xC600u, 0xC600u, 0xC600u, 0xC600u, 0xC600u, 0xCC00u, 0xF800u }, /* 'D' */
    { 0xFE00u, 0xC000u, 0xC000u, 0xC000u, 0xF800u, 0xC000u, 0xC000u, 0xC000u, 0xFE00u }, /* 'E' */
    { 0xFE00u, 0xC000u, 0xC000u, 0xC000u, 0xF800u, 0xC000u, 0xC000u, 0xC000u, 0xC000u }, /* 'F' */
    { 0x7C00u, 0xC600u, 0xC000u, 0xC000u, 0xCE00u, 0xC600u, 0xC600u, 0xC600u, 0x7C00u }, /* 'G' */
    { 0xC600u, 0xC600u, 0xC600u, 0xC600u, 0xFE00u, 0xC600u, 0xC600u, 0xC600u, 0xC600u }, /* 'H' */
    { 0x1800u, 0x3800u, 0x7800u, 0x1800u, 0x1800u, 0x1800u, 0x1800u, 0x1800u, 0x7E00u }, /* '1' */
    { 0x7C00u, 0xC600u, 0x0600u, 0x0C00u, 0x3800u, 0x6000u, 0xC000u, 0xC000u, 0xFE00u }, /* '2' */
    { 0x7C00u, 0xC600u, 0x0600u, 0x0600u, 0x3C00u, 0x0600u, 0x0600u, 0xC600u, 0x7C00u }, /* '3' */
    { 0x0C00u, 0x1C00u, 0x3C00u, 0x6C00u, 0xCC00u, 0xFE00u, 0x0C00u, 0x0C00u, 0x0C00u }, /* '4' */
    { 0xFE00u, 0xC000u, 0xC000u, 0xFC00u, 0x0600u, 0x0600u, 0x0600u, 0xC600u, 0x7C00u }, /* '5' */
    { 0x7C00u, 0xC600u, 0xC000u, 0xFC00u, 0xC600u, 0xC600u, 0xC600u, 0xC600u, 0x7C00u }, /* '6' */
    { 0xFE00u, 0xC600u, 0x0600u, 0x0C00u, 0x1800u, 0x3000u, 0x3000u, 0x3000u, 0x3000u }, /* '7' */
    { 0x7C00u, 0xC600u, 0xC600u, 0xC600u, 0x7C00u, 0xC600u, 0xC600u, 0xC600u, 0x7C00u }, /* '8' */
};

static void init_glyph_halos(void)
{
    int pt, r;
    for (pt = 1; pt <= 6; pt++) {
        for (r = 0; r < 28; r++) {
            uint32_t v = GLYPH_BODY[pt][r];
            uint32_t h = v | ((v << 1) & 0xFFFFFFF0u) | ((v >> 1) & 0xFFFFFFF0u);
            if (r > 0)  h |= GLYPH_BODY[pt][r - 1];
            if (r < 27) h |= GLYPH_BODY[pt][r + 1];
            g_glyph_halo[pt][r] = h & 0xFFFFFFF0u;
        }
    }
}

static uint32_t mac_ticks(void)
{
#if defined(__GNUC__)
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Warray-bounds"
#endif
    return (uint32_t)LMGetTicks();
#if defined(__GNUC__)
#pragma GCC diagnostic pop
#endif
}

static void draw_cstr(int x, int y, const char *s)
{
    MoveTo((short)x, (short)y);
    DrawText((Ptr)s, 0, (short)strlen(s));
}

static void draw_button(int x, int y, const char *label)
{
    Rect r;
    short len = (short)strlen(label);
    short tw = TextWidth((Ptr)label, 0, len);
    SetRect(&r, (short)x, (short)y, (short)(x + BTN_W), (short)(y + BTN_H));
    FrameRoundRect(&r, 8, 8);
    draw_cstr(x + (BTN_W - (int)tw) / 2, y + 13, label);
}

static void draw_piece(int x, int y, uint8_t pc, int dark_sq)
{
    uint8_t pt = PC_TYPE(pc);
    uint8_t col = PC_COLOR(pc);
    BitMap bm;
    Rect src, dst;

    if (pt == PT_NONE || pt > PT_KING) return;

    SetRect(&src, 0, 0, 28, 28);
    SetRect(&dst, (short)(x + 2), (short)(y + 2), (short)(x + 30), (short)(y + 30));
    bm.rowBytes = 4;
    bm.bounds = src;

    /* 1. Crisp 1-pixel white halo to separate pieces cleanly from dark-square dither */
    if (dark_sq) {
        bm.baseAddr = (Ptr)g_glyph_halo[pt];
        CopyBits(&bm, &g_win->portBits, &src, &dst, srcBic, NULL);
    }

    /* 2. Solid black Staunton silhouette */
    bm.baseAddr = (Ptr)GLYPH_BODY[pt];
    CopyBits(&bm, &g_win->portBits, &src, &dst, srcOr, NULL);

    /* 3. Carve white interior (White pieces) or crisp white detail highlights (Black pieces) */
    bm.baseAddr = (Ptr)((col == WHITE) ? GLYPH_WHITE[pt] : GLYPH_BLACK[pt]);
    CopyBits(&bm, &g_win->portBits, &src, &dst, srcBic, NULL);
}

static void draw_coord_glyph(int x, int y, int idx)
{
    BitMap bm;
    Rect src, dst;

    SetRect(&src, 0, 0, 7, 9);
    SetRect(&dst, (short)x, (short)y, (short)(x + 7), (short)(y + 9));
    bm.rowBytes = 2;
    bm.bounds = src;
    bm.baseAddr = (Ptr)COORD_GLYPH[idx];
    CopyBits(&bm, &g_win->portBits, &src, &dst, srcCopy, NULL);
}

static char *append_str(char *o, const char *s)
{
    while (*s) *o++ = *s++;
    *o = '\0';
    return o;
}

static char *append_uint(char *o, uint32_t v)
{
    char tmp[12];
    int n = 0;
    if (v == 0) { *o++ = '0'; *o = '\0'; return o; }
    while (v > 0) { tmp[n++] = (char)('0' + (v % 10u)); v /= 10u; }
    while (n > 0) *o++ = tmp[--n];
    *o = '\0';
    return o;
}

static char *append_int(char *o, int32_t v, int plus_sign)
{
    if (v < 0) { *o++ = '-'; return append_uint(o, (uint32_t)(-v)); }
    if (plus_sign) *o++ = '+';
    return append_uint(o, (uint32_t)v);
}

static void draw_status_line(void)
{
    Rect r;
    if (!g_win) return;
    SetPort(g_win);
    SetRect(&r, (short)(PANEL_X - 2), (short)(STATUS_Y - 11), WIN_W - 4, (short)(STATUS_Y + 4));
    EraseRect(&r);
    TextFont(4); /* Monaco */
    TextSize(9);
    draw_cstr(PANEL_X, STATUS_Y, g_status_str);
}

static void draw_panel(void)
{
    Rect r;
    char buf[64];
    char *p;
    int y = 32;
    int bm = book_get_mode();
    const char *bms = (bm == BOOK_MODE_OFF) ? "Off" :
                      ((bm == BOOK_MODE_VARIED) ? "Var" : "Best");

    if (!g_win) return;
    SetPort(g_win);

    SetRect(&r, (short)(PANEL_X - 4), 8, WIN_W - 4, WIN_H - 8);
    EraseRect(&r);

    TextFont(systemFont);
    TextSize(12);
    draw_cstr(PANEL_X, y, "HERACLES " HERACLES_VERSION);
    y += 18;

    TextFont(4); /* Monaco */
    TextSize(9);

    p = append_str(buf, "TT:");
    p = append_uint(p, tt_size_bytes() / 1024u);
    p = append_str(p, "K Bk:");
    p = append_uint(p, book_entry_count());
    p = append_str(p, "(");
    p = append_str(p, bms);
    append_str(p, ")");
    draw_cstr(PANEL_X, y, buf);

    draw_cstr(PANEL_X, STATUS_Y, g_status_str);
    y = STATUS_Y + 20;

    p = append_str(buf, "Move:  ");
    append_str(p, g_last_move_str);
    draw_cstr(PANEL_X, y, buf);
    y += 14;

    p = append_str(buf, "Depth: ");
    append_int(p, g_last_depth, 0);
    draw_cstr(PANEL_X, y, buf);
    y += 14;

    p = append_str(buf, "Score: ");
    p = append_int(p, (int32_t)g_last_score, 1);
    append_str(p, " cp");
    draw_cstr(PANEL_X, y, buf);
    y += 14;

    p = append_str(buf, "Nodes: ");
    append_uint(p, g_last_nodes);
    draw_cstr(PANEL_X, y, buf);
    y += 14;

    {
        uint32_t nps = g_last_ticks ? (uint32_t)((g_last_nodes * 60u) / g_last_ticks) : 0;
        p = append_str(buf, "NPS:   ");
        append_uint(p, nps);
        draw_cstr(PANEL_X, y, buf);
        y += 14;
    }

    {
        static const int fixed_s[5] = { 1, 3, 5, 15, 30 };
        p = append_str(buf, "Time:  ");
        if (g_tc_mode <= TC_FIXED_30) {
            p = append_int(p, fixed_s[g_tc_mode], 0);
            append_str(p, " sec/mv");
        } else if (g_tc_mode == TC_GAME_15M) {
            uint32_t mins = (g_clk_rem_ticks[g_board.side] + 1800u) / 3600u;
            p = append_str(p, "G/15m (");
            p = append_uint(p, mins);
            append_str(p, "m left)");
        } else {
            uint32_t mins = (g_clk_rem_ticks[g_board.side] + 1800u) / 3600u;
            int rem_m = 40 - (g_clk_moves_done[g_board.side] % 40);
            p = append_str(p, "40/2 (");
            p = append_int(p, rem_m, 0);
            p = append_str(p, "m/");
            p = append_uint(p, mins);
            append_str(p, "')");
        }
        draw_cstr(PANEL_X, y, buf);
    }

    /* Clickable Classic Mac buttons */
    draw_button(PANEL_X,  BTN_Y,                  "New Game");
    draw_button(BTN_COL2, BTN_Y,                  "Move Now");
    draw_button(PANEL_X,  BTN_Y + BTN_ROW_DY,     "Flip Brd");
    draw_button(BTN_COL2, BTN_Y + BTN_ROW_DY,     "Time +/-");

    p = append_str(buf, "Book:");
    append_str(p, bms);
    draw_button(PANEL_X,  BTN_Y + BTN_ROW_DY * 2, buf);
    draw_button(BTN_COL2, BTN_Y + BTN_ROW_DY * 2, g_ponder_enabled ? "Ponder:On" : "Ponder:Off");
}

static void draw_board(void)
{
    int r, f;
    Rect frame;

    if (!g_win) return;
    SetPort(g_win);

    /* Crisp classic Macintosh double border: 1px inner, 1px white gap, 2px outer */
    SetRect(&frame, BRD_X - 4, BRD_Y - 4, BRD_X + BRD_SZ + 4, BRD_Y + BRD_SZ + 4);
    PenSize(2, 2);
    FrameRect(&frame);
    PenSize(1, 1);
    SetRect(&frame, BRD_X - 1, BRD_Y - 1, BRD_X + BRD_SZ + 1, BRD_Y + BRD_SZ + 1);
    FrameRect(&frame);

    for (r = 0; r < 8; r++) {
        for (f = 0; f < 8; f++) {
            int br = g_flipped ? r : (7 - r);
            int bf = g_flipped ? (7 - f) : f;
            int sq88 = MAKE_SQ(bf, br);
            int x = BRD_X + f * SQ_SZ;
            int y = BRD_Y + r * SQ_SZ;
            Rect sqr;
            uint8_t pc = g_board.sq[sq88];

            int dark_sq = (((br + bf) & 1) == 0);
            SetRect(&sqr, (short)x, (short)y, (short)(x + SQ_SZ), (short)(y + SQ_SZ));
            if (dark_sq) {
                FillRect(&sqr, &qd.ltGray);
            } else {
                EraseRect(&sqr);
            }

            if (pc != PC_EMPTY) {
                draw_piece(x, y, pc, dark_sq);
            }

            if (sq88 == g_sel_sq) {
                PenSize(2, 2);
                FrameRect(&sqr);
                PenSize(1, 1);
            }
        }
    }

    /* Pixel-perfect centered 7x9 rank (1-8) and file (A-H) coordinates */
    for (f = 0; f < 8; f++) {
        int file_idx = g_flipped ? (7 - f) : f;
        draw_coord_glyph(BRD_X + f * SQ_SZ + 12, BRD_Y + BRD_SZ + 10, file_idx);
    }
    for (r = 0; r < 8; r++) {
        int rank_idx = g_flipped ? r : (7 - r);
        draw_coord_glyph(7, BRD_Y + r * SQ_SZ + 11, 8 + rank_idx);
    }

    draw_panel();
}

static int is_legal_move(Board *b, HMove m)
{
    HMove legal[MAX_MOVES];
    int n, i;
    if (m == MV_NONE) return 0;
    n = movegen_legal(b, legal);
    for (i = 0; i < n; i++) {
        if (legal[i] == m) return 1;
    }
    return 0;
}

static int game_is_over(void)
{
    HMove legal[MAX_MOVES];
    return (movegen_legal(&g_board, legal) == 0 || is_repetition_or_fifty(&g_board));
}

static void update_status_text(void)
{
    HMove legal[MAX_MOVES];
    int n = movegen_legal(&g_board, legal);
    if (n == 0) {
        if (in_check(&g_board, g_board.side)) {
            strcpy(g_status_str, (g_board.side == WHITE) ? "Checkmate! Black wins" : "Checkmate! White wins");
        } else {
            strcpy(g_status_str, "Stalemate! Draw");
        }
    } else if (is_repetition_or_fifty(&g_board)) {
        strcpy(g_status_str, "Draw (50-move / rep)");
    } else {
        strcpy(g_status_str, (g_board.side == WHITE) ? "White to move" : "Black to move");
    }
}

static int mac_poll_abort(void)
{
    EventRecord ev;
    if (g_mailbox.cmd != MB_CMD_IDLE) return 0; /* headless mailbox runs uninterrupted */
    if (EventAvail(keyDownMask | mDownMask, &ev)) {
        if (ev.what == keyDown) {
            char c = (char)(ev.message & charCodeMask);
            if ((ev.modifiers & cmdKey) && c == '.') {
                GetNextEvent(keyDownMask, &ev);
                g_abort_req = 1;
                return 1;
            }
        }
    }
    return g_abort_req;
}

static int mac_ponder_poll(void)
{
    EventRecord ev;
    if (g_mailbox.cmd != MB_CMD_IDLE) return 1;
    if (EventAvail(mDownMask | keyDownMask | autoKeyMask | updateMask | activMask, &ev)) {
        return 1;
    }
    return 0;
}

static void mac_info_cb(int depth, Score score, uint32_t nodes,
                        uint32_t elapsed_ticks, HMove best_move)
{
    g_last_depth = depth;
    g_last_score = score;
    g_last_nodes = nodes;
    g_last_ticks = elapsed_ticks;
    move_to_str(best_move, g_last_move_str);
    if (g_mailbox.cmd == MB_CMD_IDLE) {
        draw_panel();
    }
}

static void mac_ponder_info_cb(int depth, Score score, uint32_t nodes,
                               uint32_t elapsed_ticks, HMove best_move)
{
    char *p;
    (void)nodes;
    (void)elapsed_ticks;
    (void)best_move;
    if (g_mailbox.cmd != MB_CMD_IDLE) return;
    p = append_str(g_status_str, "Ponder ");
    p = append_str(p, g_ponder_move_str);
    p = append_str(p, " d");
    p = append_int(p, depth, 0);
    p = append_str(p, " ");
    append_int(p, (int32_t)score, 1);
    draw_status_line();
}

static void reset_clocks(void)
{
    uint32_t init_t = (g_tc_mode == TC_40_IN_2H) ? (7200u * 60u) : (900u * 60u);
    g_clk_rem_ticks[WHITE]  = init_t;
    g_clk_rem_ticks[BLACK]  = init_t;
    g_clk_moves_done[WHITE] = 0;
    g_clk_moves_done[BLACK] = 0;
}

static void sync_engine_menu_checks(void)
{
    MenuHandle mh = GetMenuHandle(M_ENGINE);
    short k;
    if (!mh) return;
    CheckItem(mh, MI_PONDER, (Boolean)g_ponder_enabled);
    for (k = 0; k < TC_COUNT; k++) {
        CheckItem(mh, (short)(MI_TC_BASE + k), (Boolean)(k == g_tc_mode));
    }
}

static void engine_think_and_play(void)
{
    static const uint32_t fixed_s[5] = { 1u, 3u, 5u, 15u, 30u };
    SearchLimits lim;
    SearchResult res;
    Undo u;
    int side = g_board.side;

    if (game_is_over()) return;

    g_thinking = 1;
    g_abort_req = 0;
    g_ponder_move = MV_NONE;
    g_ponder_done = 0;
    strcpy(g_status_str, "Thinking...");
    draw_status_line();

    memset(&lim, 0, sizeof(lim));
    if (g_tc_mode <= TC_FIXED_30) {
        search_alloc_time(0u, 0u, 0, fixed_s[g_tc_mode] * 60u,
                          &lim.soft_ticks, &lim.hard_ticks);
    } else if (g_tc_mode == TC_GAME_15M) {
        search_alloc_time(g_clk_rem_ticks[side], 0u, 0, 0u,
                          &lim.soft_ticks, &lim.hard_ticks);
    } else {
        int mtg = 40 - (g_clk_moves_done[side] % 40);
        search_alloc_time(g_clk_rem_ticks[side], 0u, mtg, 0u,
                          &lim.soft_ticks, &lim.hard_ticks);
    }
    lim.use_book   = (book_get_mode() != BOOK_MODE_OFF);
    lim.ticks_fn   = mac_ticks;
    lim.poll_fn    = mac_poll_abort;
    lim.info_fn    = mac_info_cb;

    search_go(&g_board, &lim, &res);

    /* Update live tournament clock */
    if (g_tc_mode >= TC_GAME_15M) {
        if (g_clk_rem_ticks[side] > res.elapsed_ticks) {
            g_clk_rem_ticks[side] -= res.elapsed_ticks;
        } else {
            g_clk_rem_ticks[side] = 60u;
        }
        g_clk_moves_done[side]++;
        if (g_tc_mode == TC_40_IN_2H && (g_clk_moves_done[side] % 40) == 0) {
            g_clk_rem_ticks[side] += 7200u * 60u;
        }
    }

    g_last_depth = res.depth;
    g_last_score = res.score;
    g_last_nodes = res.nodes;
    g_last_ticks = res.elapsed_ticks;
    if (res.best_move != MV_NONE) {
        move_to_str(res.best_move, g_last_move_str);
        if (res.from_book) {
            append_str(g_last_move_str + strlen(g_last_move_str), " bk");
        }
        make_move(&g_board, res.best_move, &u);
        g_ponder_move = res.ponder_move;
    }

    g_thinking = 0;
    g_sel_sq = -1;
    g_ponder_done = 0;
    g_ponder_resume_tick = mac_ticks() + 45u;
    update_status_text();
    draw_board();
}

static HMove pick_ponder_move(void)
{
    TTEntry *tte;
    SearchLimits lim;
    SearchResult res;

    if (is_legal_move(&g_board, g_ponder_move)) {
        return g_ponder_move;
    }
    tte = tt_probe(g_board.hash, g_board.hash_hi);
    if (tte && is_legal_move(&g_board, tte->move)) {
        return tte->move;
    }
    if (book_get_mode() != BOOK_MODE_OFF) {
        HMove bm = book_probe(&g_board);
        if (is_legal_move(&g_board, bm)) {
            return bm;
        }
    }

    /* Quick interruptible depth-3 search to predict the human's likeliest move */
    memset(&lim, 0, sizeof(lim));
    lim.max_depth = 3;
    lim.use_book  = 0;
    lim.ticks_fn  = mac_ticks;
    lim.poll_fn   = mac_ponder_poll;
    search_go(&g_board, &lim, &res);
    if (!res.stopped && is_legal_move(&g_board, res.best_move)) {
        return res.best_move;
    }
    return MV_NONE;
}

static void ponder_think(void)
{
    HMove pm;
    Undo u;
    SearchLimits lim;
    SearchResult res;
    char *p;

    if (!g_ponder_enabled || g_ponder_done || g_thinking || g_mailbox.cmd != MB_CMD_IDLE) {
        return;
    }
    if (game_is_over()) {
        g_ponder_done = 1;
        return;
    }

    pm = pick_ponder_move();
    if (pm == MV_NONE) {
        g_ponder_resume_tick = mac_ticks() + 45u;
        return;
    }
    g_ponder_move = pm;
    move_to_str(pm, g_ponder_move_str);

    if (!make_move(&g_board, pm, &u)) {
        g_ponder_move = MV_NONE;
        g_ponder_done = 1;
        return;
    }
    if (game_is_over()) {
        unmake_move(&g_board, &u);
        g_ponder_done = 1;
        return;
    }

    p = append_str(g_status_str, "Ponder ");
    p = append_str(p, g_ponder_move_str);
    append_str(p, "...");
    draw_status_line();

    memset(&lim, 0, sizeof(lim));
    lim.use_book = 0;
    lim.ticks_fn = mac_ticks;
    lim.poll_fn  = mac_ponder_poll;
    lim.info_fn  = mac_ponder_info_cb;

    search_go(&g_board, &lim, &res);

    /* Always restore the real position cleanly before handling any UI event */
    unmake_move(&g_board, &u);

    if (!res.stopped) {
        g_ponder_done = 1;
    }
    g_ponder_resume_tick = mac_ticks() + 45u;
    update_status_text();
    draw_status_line();
}

static void reset_game(void)
{
    board_set_startpos(&g_board);
    tt_clear();
    search_clear_state();
    reset_clocks();
    g_sel_sq = -1;
    g_ponder_move = MV_NONE;
    g_ponder_done = 0;
    g_ponder_resume_tick = mac_ticks() + 45u;
    g_last_depth = 0;
    g_last_score = 0;
    g_last_nodes = 0;
    g_last_ticks = 0;
    strcpy(g_last_move_str, "-");
    update_status_text();
    draw_board();
}

static void cycle_think_time(void)
{
    g_tc_mode = (g_tc_mode + 1) % TC_COUNT;
    reset_clocks();
    sync_engine_menu_checks();
    draw_panel();
}

static void cycle_book_mode(void)
{
    int m = book_get_mode();
    if (m == BOOK_MODE_BEST) book_set_mode(BOOK_MODE_VARIED);
    else if (m == BOOK_MODE_VARIED) book_set_mode(BOOK_MODE_OFF);
    else book_set_mode(BOOK_MODE_BEST);
    draw_panel();
}

static void toggle_ponder(void)
{
    g_ponder_enabled = !g_ponder_enabled;
    g_ponder_done = 0;
    g_ponder_resume_tick = mac_ticks() + 30u;
    if (!g_ponder_enabled) {
        g_ponder_move = MV_NONE;
        update_status_text();
    }
    sync_engine_menu_checks();
    draw_panel();
}

static void handle_mailbox(void)
{
    uint32_t cmd = g_mailbox.cmd;
    if (cmd == MB_CMD_IDLE) return;

    /* Evaluations via mailbox must never ponder */
    g_ponder_enabled = 0;
    g_ponder_move = MV_NONE;
    g_ponder_done = 1;

    g_mailbox.status = MB_ST_BUSY;

    if (cmd == MB_CMD_NEW_GAME) {
        board_set_startpos(&g_board);
        tt_clear();
        search_clear_state();
        board_to_fen(&g_board, (char *)g_mailbox.fen, sizeof(g_mailbox.fen));
        g_mailbox.status = MB_ST_DONE;
    } else if (cmd == MB_CMD_SET_FEN) {
        char fen_copy[128];
        memcpy(fen_copy, (const void *)g_mailbox.fen, sizeof(fen_copy));
        fen_copy[127] = '\0';
        if (board_set_fen(&g_board, fen_copy)) {
            g_mailbox.status = MB_ST_DONE;
        } else {
            g_mailbox.status = MB_ST_ERR;
        }
    } else if (cmd == MB_CMD_PLAY_MOVE) {
        char mstr[8];
        HMove m;
        Undo u;
        memcpy(mstr, (const void *)g_mailbox.move_str, 8);
        mstr[7] = '\0';
        m = move_from_str(&g_board, mstr);
        if (m != MV_NONE && make_move(&g_board, m, &u)) {
            board_to_fen(&g_board, (char *)g_mailbox.fen, sizeof(g_mailbox.fen));
            g_mailbox.status = MB_ST_DONE;
        } else {
            g_mailbox.status = MB_ST_ERR;
        }
    } else if (cmd == MB_CMD_SEARCH) {
        SearchLimits lim;
        SearchResult res;
        char mbuf[8];
        memset(&lim, 0, sizeof(lim));
        lim.max_depth  = (int)g_mailbox.arg_depth;
        lim.soft_ticks = g_mailbox.arg_soft_ticks;
        lim.hard_ticks = g_mailbox.arg_hard_ticks;
        if (g_mailbox.arg_max_nodes == 0xFFFFFFFFu) {
            lim.max_nodes = 0;
            lim.use_book  = 1;
        } else {
            lim.max_nodes = g_mailbox.arg_max_nodes;
            lim.use_book  = 0;
        }
        lim.ticks_fn   = mac_ticks;

        search_go(&g_board, &lim, &res);
        move_to_str(res.best_move, mbuf);

        g_mailbox.out_best_move = (uint32_t)res.best_move;
        g_mailbox.out_score     = (int32_t)res.score;
        g_mailbox.out_depth     = (uint32_t)res.depth;
        g_mailbox.out_nodes     = res.nodes;
        g_mailbox.out_ticks     = res.elapsed_ticks;
        memcpy((void *)g_mailbox.move_str, mbuf, 8);
        g_mailbox.status = MB_ST_DONE;
    } else if (cmd == MB_CMD_PERFT) {
        uint32_t t0 = mac_ticks();
        uint64_t nodes = perft(&g_board, (int)g_mailbox.arg_depth);
        uint32_t dt = mac_ticks() - t0;
        g_mailbox.out_nodes = (uint32_t)nodes;
        g_mailbox.out_ticks = dt;
        g_mailbox.status = MB_ST_DONE;
    } else if (cmd == MB_CMD_EVAL) {
        g_mailbox.out_score = (int32_t)eval_position(&g_board);
        g_mailbox.status = MB_ST_DONE;
    } else {
        g_mailbox.status = MB_ST_ERR;
    }

    g_mailbox.cmd = MB_CMD_IDLE;
}

static void handle_click(Point pt)
{
    GlobalToLocal(&pt);
    g_ponder_resume_tick = mac_ticks() + 45u;

    /* Check board click */
    if (pt.h >= BRD_X && pt.h < BRD_X + BRD_SZ &&
        pt.v >= BRD_Y && pt.v < BRD_Y + BRD_SZ) {
        int col = (pt.h - BRD_X) / SQ_SZ;
        int row = (pt.v - BRD_Y) / SQ_SZ;
        int bf = g_flipped ? (7 - col) : col;
        int br = g_flipped ? row : (7 - row);
        int sq88 = MAKE_SQ(bf, br);

        if (g_sel_sq < 0) {
            uint8_t pc = g_board.sq[sq88];
            if (pc != PC_EMPTY && PC_COLOR(pc) == g_board.side) {
                g_sel_sq = sq88;
                draw_board();
            }
        } else if (g_sel_sq == sq88) {
            g_sel_sq = -1;
            draw_board();
        } else {
            /* Try to find legal move from g_sel_sq to sq88 */
            HMove legal[MAX_MOVES];
            int n = movegen_legal(&g_board, legal);
            HMove chosen = MV_NONE;
            int i;
            for (i = 0; i < n; i++) {
                if (MV_FROM88(legal[i]) == (uint8_t)g_sel_sq &&
                    MV_TO88(legal[i]) == (uint8_t)sq88) {
                    chosen = legal[i];
                    if (!MV_IS_PROMO(chosen) || MV_PROMO_PT(chosen) == PT_QUEEN) {
                        break;
                    }
                }
            }
            if (chosen != MV_NONE) {
                Undo u;
                move_to_str(chosen, g_last_move_str);
                make_move(&g_board, chosen, &u);
                g_sel_sq = -1;
                g_ponder_move = MV_NONE;
                g_ponder_done = 0;
                update_status_text();
                draw_board();
                /* Auto-reply if game not over */
                if (!game_is_over()) {
                    engine_think_and_play();
                }
            } else {
                /* Re-select if clicked own piece */
                uint8_t pc = g_board.sq[sq88];
                g_sel_sq = (pc != PC_EMPTY && PC_COLOR(pc) == g_board.side) ? sq88 : -1;
                draw_board();
            }
        }
        return;
    }

    /* Panel buttons */
    if (pt.v >= BTN_Y && pt.v < BTN_Y + BTN_H) {
        if (pt.h >= PANEL_X && pt.h < PANEL_X + BTN_W) {
            reset_game();
        } else if (pt.h >= BTN_COL2 && pt.h < BTN_COL2 + BTN_W) {
            engine_think_and_play();
        }
    } else if (pt.v >= BTN_Y + BTN_ROW_DY && pt.v < BTN_Y + BTN_ROW_DY + BTN_H) {
        if (pt.h >= PANEL_X && pt.h < PANEL_X + BTN_W) {
            g_flipped = !g_flipped;
            draw_board();
        } else if (pt.h >= BTN_COL2 && pt.h < BTN_COL2 + BTN_W) {
            cycle_think_time();
        }
    } else if (pt.v >= BTN_Y + BTN_ROW_DY * 2 && pt.v < BTN_Y + BTN_ROW_DY * 2 + BTN_H) {
        if (pt.h >= PANEL_X && pt.h < PANEL_X + BTN_W) {
            cycle_book_mode();
        } else if (pt.h >= BTN_COL2 && pt.h < BTN_COL2 + BTN_W) {
            toggle_ponder();
        }
    }
}

static int handle_menu(long choice)
{
    short menuID = HiWord(choice);
    short item   = LoWord(choice);

    g_ponder_resume_tick = mac_ticks() + 45u;

    if (menuID == M_FILE) {
        if (item == 1) reset_game();
        else if (item == 3) return 0; /* Quit */
    } else if (menuID == M_ENGINE) {
        if (item == MI_MOVE_NOW) engine_think_and_play();
        else if (item == MI_FLIP) { g_flipped = !g_flipped; draw_board(); }
        else if (item == MI_BOOK) cycle_book_mode();
        else if (item == MI_PONDER) toggle_ponder();
        else if (item >= MI_TC_BASE && item < MI_TC_BASE + TC_COUNT) {
            g_tc_mode = item - MI_TC_BASE;
            reset_clocks();
            sync_engine_menu_checks();
            draw_panel();
        }
    }

    HiliteMenu(0);
    return 1;
}

static void init_tt_mac(void)
{
    /* Allocate largest power-of-2 TT up to 1 MB that fits comfortably in heap */
    static const uint32_t sizes[] = {
        1u * 1024u * 1024u,
        512u * 1024u,
        256u * 1024u,
        128u * 1024u
    };
    int i;
    for (i = 0; i < 4; i++) {
        if ((uint32_t)FreeMem() > sizes[i] + 196608u) {
            Ptr p = NewPtr((Size)sizes[i]);
            if (p) {
                tt_init_buf(p, sizes[i]);
                return;
            }
        }
    }
    /* Fallback tiny TT */
    {
        Ptr p = NewPtr(32768);
        if (p) {
            tt_init_buf(p, 32768);
        }
    }
}

/* Optional accelerator. Prefer the full TT and leave space for the UI. */
uint32_t *edge_memory(uint32_t bytes)
{
    if ((uint32_t)FreeMem() < bytes + 131072u) return NULL;
    return (uint32_t *)NewPtr((Size)bytes);
}

int main(void)
{
    Rect wrect;
    Handle mbar;
    int running = 1;

    /* Reserve 48 KB extra stack before expanding heap */
    SetApplLimit((Ptr)((char *)LMGetApplLimit() - 49152L));
    MaxApplZone();

    InitGraf(&qd.thePort);
    InitFonts();
    InitWindows();
    InitMenus();
    TEInit();
    InitDialogs(NULL);
    InitCursor();

    mbar = GetNewMBar(128);
    if (mbar) {
        SetMenuBar(mbar);
        AppendResMenu(GetMenuHandle(M_APPLE), 'DRVR');
        DrawMenuBar();
    }

    init_glyph_halos();

    /* Initialize chess engine tables & Transposition Table */
#ifdef MEMDIAG
    /* Diagnostic builds only: free memory around each allocation, written to
     * the mailbox padding (+0xC4, big-endian longs) for the host to PEEK. */
    uint32_t *diag = (uint32_t *)(void *)g_mailbox.pad;
    extern uint32_t *edge_bank;
    diag[0] = (uint32_t)FreeMem(); diag[1] = (uint32_t)MaxBlock();
#endif
    board_init_tables();
#ifdef MEMDIAG
    diag[2] = (uint32_t)FreeMem(); diag[3] = (uint32_t)MaxBlock();
#endif
    book_seed(mac_ticks() ^ 0x5A3C9E17u);
    init_tt_mac();
#ifdef MEMDIAG
    diag[4] = (uint32_t)FreeMem(); diag[5] = (uint32_t)MaxBlock();
#endif
    extern void init_edges(void);
    init_edges();
#ifdef MEMDIAG
    diag[6] = (uint32_t)FreeMem(); diag[7] = (uint32_t)MaxBlock();
    diag[8] = 1 | ((edge_bank != NULL) << 1);   /* bit 0: quiet decoder, now without a table */
#endif
    g_mailbox.out_tt_bytes = tt_size_bytes();
    g_mailbox.magic[0] = 'H';
    board_set_startpos(&g_board);
    search_clear_state();
    reset_clocks();
    sync_engine_menu_checks();
    update_status_text();

    SetRect(&wrect, WIN_LEFT, WIN_TOP, WIN_LEFT + WIN_W, WIN_TOP + WIN_H);
    g_win = NewWindow(NULL, &wrect, (ConstStringPtr)"\pHeracles Chess", true, noGrowDocProc,
                      (WindowPtr)-1L, true, 0L);
    if (g_win) {
        SetPort(g_win);
        draw_board();
        ValidRect(&g_win->portRect);
    }

    (void)g_human_side;
#ifdef MEMDIAG
    /* After the window and the first board drawing. */
    diag[9] = (uint32_t)FreeMem(); diag[10] = (uint32_t)MaxBlock();
#endif

    while (running) {
        EventRecord ev;

        /* Check Max Plus RAM mailbox first (instantaneous when idle) */
        if (g_mailbox.cmd != MB_CMD_IDLE) {
            handle_mailbox();
            continue;
        }

        SystemTask();
        if (GetNextEvent(everyEvent, &ev)) {
            switch (ev.what) {
                case mouseDown: {
                    WindowPtr which;
                    short part = FindWindow(ev.where, &which);
                    if (part == inMenuBar) {
                        running = handle_menu(MenuSelect(ev.where));
                    } else if (part == inDrag && which == g_win) {
                        DragWindow(which, ev.where, &qd.screenBits.bounds);
                        g_ponder_resume_tick = mac_ticks() + 45u;
                    } else if (part == inGoAway && which == g_win) {
                        if (TrackGoAway(which, ev.where)) running = 0;
                    } else if (part == inContent && which == g_win) {
                        SelectWindow(which);
                        SetPort(which);
                        handle_click(ev.where);
                    }
                    break;
                }
                case keyDown:
                case autoKey: {
                    char c = (char)(ev.message & charCodeMask);
                    if (ev.modifiers & cmdKey) {
                        running = handle_menu(MenuKey(c));
                    }
                    break;
                }
                case updateEvt: {
                    WindowPtr wp = (WindowPtr)ev.message;
                    if (wp == g_win) {
                        BeginUpdate(wp);
                        draw_board();
                        EndUpdate(wp);
                    }
                    break;
                }
                default:
                    break;
            }
        } else if (g_ponder_enabled && !g_ponder_done && !g_thinking &&
                   g_mailbox.cmd == MB_CMD_IDLE &&
                   (int32_t)(mac_ticks() - g_ponder_resume_tick) >= 0) {
            ponder_think();
        }
    }

    ExitToShell();
    return 0;
}
