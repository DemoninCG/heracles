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

/* Last search telemetry */
static int      g_last_depth = 0;
static Score    g_last_score = 0;
static uint32_t g_last_nodes = 0;
static uint32_t g_last_ticks = 0;
static char     g_last_move_str[12] = "-";
static char     g_status_str[48] = "Ready (White to move)";

/* RAM Mailbox for Max Plus headless evaluation (volatile so compiler keeps accesses) */
volatile HeraclesMailbox g_mailbox = {
    { 'H', 'R', 'C', '1', 'M', 'A', 'I', 'L' },
#ifdef HERACLES_TIMING
    2,
#else
    1,
#endif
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

#define BRD_X       18
#define BRD_Y       12
#define SQ_SZ       32
#define BRD_SZ      (SQ_SZ * 8)

#define PANEL_X     (BRD_X + BRD_SZ + 16)

/* Menu IDs */
#define M_APPLE     128
#define M_FILE      129
#define M_ENGINE    130

/* Minimal 16x16 1-bit chess piece glyphs (silhouette + inner outline for White vs Black) */
static const uint16_t GLYPH_MASK[7][16] = {
    { 0 }, /* PT_NONE */
    /* Pawn */
    { 0x0000, 0x0000, 0x03C0, 0x07E0, 0x07E0, 0x03C0, 0x07E0, 0x03C0,
      0x03C0, 0x07E0, 0x0FF0, 0x1FF8, 0x1FF8, 0x3FFC, 0x3FFC, 0x0000 },
    /* Knight */
    { 0x0000, 0x0380, 0x07C0, 0x0FE0, 0x1FF0, 0x3FF8, 0x3DF8, 0x7C78,
      0x38F0, 0x01F0, 0x03F0, 0x07F8, 0x0FF8, 0x1FFC, 0x3FFC, 0x0000 },
    /* Bishop */
    { 0x0000, 0x0180, 0x03C0, 0x0180, 0x07E0, 0x0FF0, 0x0FF0, 0x0FF0,
      0x07E0, 0x03C0, 0x07E0, 0x0FF0, 0x1FF8, 0x3FFC, 0x3FFC, 0x0000 },
    /* Rook */
    { 0x0000, 0x366C, 0x366C, 0x3FFC, 0x3FFC, 0x1FF8, 0x0FF0, 0x0FF0,
      0x0FF0, 0x0FF0, 0x0FF0, 0x1FF8, 0x1FF8, 0x3FFC, 0x3FFC, 0x0000 },
    /* Queen */
    { 0x0000, 0x8181, 0xC3C3, 0x67E6, 0x7FFE, 0x3FFC, 0x3FFC, 0x1FF8,
      0x1FF8, 0x0FF0, 0x0FF0, 0x1FF8, 0x1FF8, 0x3FFC, 0x3FFC, 0x0000 },
    /* King */
    { 0x0180, 0x07E0, 0x0180, 0x03C0, 0x3FFC, 0x7FFE, 0x7FFE, 0x7FFE,
      0x3FFC, 0x1FF8, 0x0FF0, 0x1FF8, 0x1FF8, 0x3FFC, 0x3FFC, 0x0000 }
};

static const uint16_t GLYPH_WHITE[7][16] = {
    { 0 }, /* PT_NONE */
    /* Pawn interior */
    { 0x0000, 0x0000, 0x0000, 0x03C0, 0x03C0, 0x0180, 0x03C0, 0x0180,
      0x0180, 0x03C0, 0x07E0, 0x0FF0, 0x0FF0, 0x1FF8, 0x0000, 0x0000 },
    /* Knight interior */
    { 0x0000, 0x0000, 0x0380, 0x07C0, 0x0FE0, 0x1DF0, 0x18F0, 0x3830,
      0x0060, 0x00E0, 0x01E0, 0x03F0, 0x07F0, 0x0FF8, 0x0000, 0x0000 },
    /* Bishop interior */
    { 0x0000, 0x0000, 0x0180, 0x0000, 0x03C0, 0x0660, 0x07E0, 0x0660,
      0x03C0, 0x0180, 0x03C0, 0x07E0, 0x0FF0, 0x1FF8, 0x0000, 0x0000 },
    /* Rook interior */
    { 0x0000, 0x0000, 0x0000, 0x1FF8, 0x1FF8, 0x0FF0, 0x07E0, 0x07E0,
      0x07E0, 0x07E0, 0x07E0, 0x0FF0, 0x0FF0, 0x1FF8, 0x0000, 0x0000 },
    /* White Queen interior (keep crown spikes crisp) */
    { 0x0000, 0x0000, 0x0000, 0x2424, 0x3FFC, 0x1FF8, 0x1FF8, 0x0FF0,
      0x0FF0, 0x07E0, 0x07E0, 0x0FF0, 0x0FF0, 0x1FF8, 0x0000, 0x0000 },
    /* King interior */
    { 0x0000, 0x0180, 0x0000, 0x0180, 0x1FF8, 0x3DFC, 0x3DFC, 0x3FFC,
      0x1FF8, 0x0FF0, 0x07E0, 0x0FF0, 0x0FF0, 0x1FF8, 0x0000, 0x0000 }
};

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

static void draw_piece(int x, int y, uint8_t pc)
{
    uint8_t pt = PC_TYPE(pc);
    uint8_t col = PC_COLOR(pc);
    BitMap bm;
    Rect src, dst;

    if (pt == PT_NONE || pt > PT_KING) return;

    SetRect(&src, 0, 0, 16, 16);
    SetRect(&dst, (short)(x + 4), (short)(y + 4), (short)(x + 28), (short)(y + 28));
    bm.rowBytes = 2;
    bm.bounds = src;

    /* Draw black outline/silhouette first */
    bm.baseAddr = (Ptr)GLYPH_MASK[pt];
    CopyBits(&bm, &g_win->portBits, &src, &dst, srcOr, NULL);

    /* For White pieces, carve white interior */
    if (col == WHITE) {
        bm.baseAddr = (Ptr)GLYPH_WHITE[pt];
        CopyBits(&bm, &g_win->portBits, &src, &dst, srcBic, NULL);
    }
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

static void draw_panel(void)
{
    Rect r;
    char buf[64];
    char *p;
    int y = 36;

    SetRect(&r, (short)(PANEL_X - 4), 8, WIN_W - 4, WIN_H - 8);
    EraseRect(&r);

    TextFont(systemFont);
    TextSize(12);
    draw_cstr(PANEL_X, y, "HERACLES 3.2");
    y += 18;

    TextFont(4); /* Monaco */
    TextSize(9);

    {
        int bm = book_get_mode();
        const char *bms = (bm == BOOK_MODE_OFF) ? "Off" :
                          ((bm == BOOK_MODE_VARIED) ? "Var" : "Best");
        p = append_str(buf, "TT:");
        p = append_uint(p, tt_size_bytes() / 1024u);
        p = append_str(p, "K Bk:");
        p = append_uint(p, book_entry_count());
        p = append_str(p, "(");
        p = append_str(p, bms);
        append_str(p, ")");
        draw_cstr(PANEL_X, y, buf);
        y += 16;
    }

    draw_cstr(PANEL_X, y, g_status_str);
    y += 20;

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
        y += 22;
    }

    /* Simple clickable buttons in panel */
    SetRect(&r, PANEL_X, (short)y, PANEL_X + 86, (short)(y + 20));
    FrameRoundRect(&r, 8, 8);
    draw_cstr(PANEL_X + 14, y + 13, "New Game");

    SetRect(&r, PANEL_X + 94, (short)y, PANEL_X + 180, (short)(y + 20));
    FrameRoundRect(&r, 8, 8);
    draw_cstr(PANEL_X + 108, y + 13, "Move Now");
    y += 28;

    SetRect(&r, PANEL_X, (short)y, PANEL_X + 86, (short)(y + 20));
    FrameRoundRect(&r, 8, 8);
    draw_cstr(PANEL_X + 12, y + 13, "Flip Brd");

    SetRect(&r, PANEL_X + 94, (short)y, PANEL_X + 180, (short)(y + 20));
    FrameRoundRect(&r, 8, 8);
    draw_cstr(PANEL_X + 104, y + 13, "Time +/-");
}

static void draw_board(void)
{
    int r, f;
    Rect frame;

    if (!g_win) return;
    SetPort(g_win);

    /* Outer border */
    SetRect(&frame, BRD_X - 2, BRD_Y - 2, BRD_X + BRD_SZ + 2, BRD_Y + BRD_SZ + 2);
    PenSize(2, 2);
    FrameRect(&frame);
    PenSize(1, 1);

    for (r = 0; r < 8; r++) {
        for (f = 0; f < 8; f++) {
            int br = g_flipped ? r : (7 - r);
            int bf = g_flipped ? (7 - f) : f;
            int sq88 = MAKE_SQ(bf, br);
            int x = BRD_X + f * SQ_SZ;
            int y = BRD_Y + r * SQ_SZ;
            Rect sqr;
            uint8_t pc = g_board.sq[sq88];

            SetRect(&sqr, (short)x, (short)y, (short)(x + SQ_SZ), (short)(y + SQ_SZ));
            if (((br + bf) & 1) == 0) {
                FillRect(&sqr, &qd.ltGray);
            } else {
                EraseRect(&sqr);
            }

            if (pc != PC_EMPTY) {
                draw_piece(x, y, pc);
            }

            if (sq88 == g_sel_sq) {
                PenSize(2, 2);
                FrameRect(&sqr);
                PenSize(1, 1);
            }
        }
    }

    /* File/rank labels */
    TextFont(4); /* Monaco */
    TextSize(9);
    for (f = 0; f < 8; f++) {
        char ch[2];
        ch[0] = (char)('a' + (g_flipped ? (7 - f) : f));
        ch[1] = '\0';
        draw_cstr(BRD_X + f * SQ_SZ + 13, BRD_Y + BRD_SZ + 12, ch);
    }
    for (r = 0; r < 8; r++) {
        char ch[2];
        ch[0] = (char)('1' + (g_flipped ? r : (7 - r)));
        ch[1] = '\0';
        draw_cstr(4, BRD_Y + r * SQ_SZ + 20, ch);
    }

    draw_panel();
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
    } else if (game_draw_automatic(&g_board)) {
        strcpy(g_status_str, "Draw (75-move / rep)");
    } else if (game_draw_claimable(&g_board)) {
        strcpy(g_status_str, "Draw claim available");
    } else {
        strcpy(g_status_str, (g_board.side == WHITE) ? "White to move" : "Black to move");
    }
}

static int ui_search(void)
{
#ifdef HERACLES_TIMING
    if (g_mailbox.trial[0] & 1) return 1;
#endif
    return g_mailbox.cmd == MB_CMD_IDLE;
}

static int mac_poll_abort(void)
{
    EventRecord ev;
    if (!ui_search()) return 0;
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

static void mac_info_cb(int depth, Score score, uint32_t nodes,
                        uint32_t elapsed_ticks, HMove best_move)
{
    g_last_depth = depth;
    g_last_score = score;
    g_last_nodes = nodes;
    g_last_ticks = elapsed_ticks;
    move_to_str(best_move, g_last_move_str);
    if (ui_search()) {
        draw_panel();
    }
}

static void reset_clocks(void)
{
    uint32_t init_t = (g_tc_mode == TC_40_IN_2H) ? (7200u * 60u) : (900u * 60u);
    g_clk_rem_ticks[WHITE]  = init_t;
    g_clk_rem_ticks[BLACK]  = init_t;
    g_clk_moves_done[WHITE] = 0;
    g_clk_moves_done[BLACK] = 0;
}

static void sync_tc_menu_checks(void)
{
    MenuHandle mh = GetMenuHandle(M_ENGINE);
    short k;
    if (!mh) return;
    for (k = 0; k < TC_COUNT; k++) {
        CheckItem(mh, (short)(5 + k), (Boolean)(k == g_tc_mode));
    }
}

static void engine_think_and_play(void)
{
    static const uint32_t fixed_s[5] = { 1u, 3u, 5u, 15u, 30u };
    SearchLimits lim;
    SearchResult res;
    int side = g_board.side;

    if (game_draw_automatic(&g_board)) return;
    g_thinking = 1;
    g_abort_req = 0;
    strcpy(g_status_str, "Thinking...");
    draw_panel();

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
        play_game_move(&g_board, res.best_move);
    }

    g_thinking = 0;
    g_sel_sq = -1;
    update_status_text();
    draw_board();
}

static void reset_game(void)
{
    board_set_startpos(&g_board);
    tt_clear();
    search_clear_state();
    reset_clocks();
    g_sel_sq = -1;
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
    sync_tc_menu_checks();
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

static void handle_mailbox(void)
{
    uint32_t cmd = g_mailbox.cmd;
    if (cmd == MB_CMD_IDLE) return;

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
        memcpy(mstr, (const void *)g_mailbox.move_str, 8);
        mstr[7] = '\0';
        m = move_from_str(&g_board, mstr);
        if (m != MV_NONE && play_game_move(&g_board, m)) {
            board_to_fen(&g_board, (char *)g_mailbox.fen, sizeof(g_mailbox.fen));
            g_mailbox.status = MB_ST_DONE;
        } else {
            g_mailbox.status = MB_ST_ERR;
        }
    } else if (cmd == MB_CMD_SEARCH) {
        SearchLimits lim;
        SearchResult res;
        char mbuf[8];
#ifdef NODE_VIEW
        extern uint32_t view_start;
        extern int16_t view_data[][16];
        memcpy(&view_start, (const void *)g_mailbox.pad, 4);
        *(volatile uint32_t *)(g_mailbox.pad + 4) = (uint32_t)view_data;
#endif
#ifdef HERACLES_TIMING
        uint32_t begin = mac_ticks();
#endif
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

#ifdef HERACLES_TIMING
        if (ui_search()) {
            g_abort_req = 0;
            lim.info_fn = mac_info_cb;
            lim.poll_fn = mac_poll_abort;
            draw_panel();
        }
#endif
        search_go(&g_board, &lim, &res);
        move_to_str(res.best_move, mbuf);

        g_mailbox.out_best_move = (uint32_t)res.best_move;
        g_mailbox.out_score     = (int32_t)res.score;
        g_mailbox.out_depth     = (uint32_t)res.depth;
        g_mailbox.out_nodes     = res.nodes;
        g_mailbox.out_ticks     = res.elapsed_ticks;
        memcpy((void *)g_mailbox.move_str, mbuf, 8);
#ifdef HERACLES_TIMING
        if (ui_search()) draw_board();
        g_mailbox.trial[1] = lim.soft_ticks;
        g_mailbox.trial[2] = lim.hard_ticks;
        g_mailbox.trial[3] = res.stop_reason;
        g_mailbox.trial[4] = res.chosen_depth;
        g_mailbox.trial[5] = res.completed_move;
        g_mailbox.trial[6] = res.completed_nodes;
        g_mailbox.trial[7] = mac_ticks() - begin;
#endif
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
    int y_btn = 186; /* matches draw_panel button start */

    GlobalToLocal(&pt);

    /* Check board click */
    if (pt.h >= BRD_X && pt.h < BRD_X + BRD_SZ &&
        pt.v >= BRD_Y && pt.v < BRD_Y + BRD_SZ) {
        if (game_draw_automatic(&g_board)) return;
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
                move_to_str(chosen, g_last_move_str);
                play_game_move(&g_board, chosen);
                g_sel_sq = -1;
                update_status_text();
                draw_board();
                /* Auto-reply if game not over */
                if (movegen_legal(&g_board, legal) > 0 && !game_draw_claimable(&g_board)) {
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
    if (pt.v >= y_btn && pt.v < y_btn + 20) {
        if (pt.h >= PANEL_X && pt.h < PANEL_X + 86) {
            reset_game();
        } else if (pt.h >= PANEL_X + 94 && pt.h < PANEL_X + 180) {
            engine_think_and_play();
        }
    } else if (pt.v >= y_btn + 28 && pt.v < y_btn + 48) {
        if (pt.h >= PANEL_X && pt.h < PANEL_X + 86) {
            g_flipped = !g_flipped;
            draw_board();
        } else if (pt.h >= PANEL_X + 94 && pt.h < PANEL_X + 180) {
            cycle_think_time();
        }
    }
}

static int handle_menu(long choice)
{
    short menuID = HiWord(choice);
    short item   = LoWord(choice);

    if (menuID == M_FILE) {
        if (item == 1) reset_game();
        else if (item == 3) return 0; /* Quit */
    } else if (menuID == M_ENGINE) {
        if (item == 1) engine_think_and_play();
        else if (item == 2) { g_flipped = !g_flipped; draw_board(); }
        else if (item == 3) cycle_book_mode();
        else if (item >= 5 && item < 5 + TC_COUNT) {
            g_tc_mode = item - 5;
            reset_clocks();
            sync_tc_menu_checks();
            draw_panel();
        }
    }

    HiliteMenu(0);
    return 1;
}

static void init_tt_mac(void)
{
    /* 64K two-way buckets. The other 512 KiB now goes to the eval cache. */
    static const uint32_t sizes[] = {
        1536u * 1024u, 768u * 1024u, 384u * 1024u, 192u * 1024u, 96u * 1024u
    };
    int i;
    for (i = 0; i < 5; i++) {
        if ((uint32_t)FreeMem() > sizes[i] + 196608u) {
            Ptr p = NewPtr((Size)sizes[i]);
            if (p) {
                tt_init_buf(p, sizes[i]);
                g_mailbox.out_tt_bytes = tt_size_bytes();
                return;
            }
        }
    }
    /* Fallback tiny TT */
    {
        Ptr p = NewPtr(32768);
        if (p) {
            tt_init_buf(p, 32768);
            g_mailbox.out_tt_bytes = tt_size_bytes();
        }
    }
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

    /* Initialize chess engine tables and allocate the TT. */
    board_init_tables();
    book_seed(mac_ticks() ^ 0x5A3C9E17u);
    init_tt_mac();
    board_set_startpos(&g_board);
    search_clear_state();
    reset_clocks();
    update_status_text();

    SetRect(&wrect, WIN_LEFT, WIN_TOP, WIN_LEFT + WIN_W, WIN_TOP + WIN_H);
    g_win = NewWindow(NULL, &wrect, (ConstStringPtr)"\pHeracles Chess", true, noGrowDocProc,
                      (WindowPtr)-1L, true, 0L);
    if (g_win) {
        SetPort(g_win);
        draw_board();
    }

    (void)g_human_side;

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
        }
    }

    ExitToShell();
    return 0;
}
