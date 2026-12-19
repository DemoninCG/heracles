/* Compile against an isolated unity build so we can report the move and
 * score actually submitted, including interrupted iterations. */
#include <stdio.h>
#include <stdlib.h>
#if defined(GRAFT_AUDIT) || defined(TRAFFIC_AUDIT)
/* Host-only ablations of the evidence read by search.c. Retain all
 * ordering moves, TT writes, replacement decisions and history updates.
 * Never link this diagnostic into a playing binary. */
#include "board.c"
#include "movegen.c"
#include "nnue.c"
#ifdef TRAFFIC_AUDIT
#include "traffic.h"
#endif
#include "eval.c"
#include "tt.c"
#include "book.c"
#ifdef WITHIN_TURN
#undef TT_FLAG
#define TT_FLAG(e) (TT_AGE(e) == g_age ? ((e)->flags_age & 3u) : TT_NONE)
#endif
#ifdef IGNORE_PATH
/* Deliberately unsafe negative control for the price of history alone. */
#define tt_usable(entry, board) 1
#endif
#include "search.c"
#else
#include "engine_unity.c"
#endif

#ifdef RELEASE_PROBE
static int play_game_move(Board *b, HMove move)
{
    Undo u;
    return make_move(b, move, &u);
}
#endif

static void info(int d, Score s, uint32_t n, uint32_t t, HMove m)
{
    (void)t;
    printf("%d:%d:%u:%04x ", d, s, n, m);
}

int main(int argc, char **argv)
{
    Board b;
    SearchLimits lim = {0};
    SearchResult res;
    char line[4096], move[8];
    if (argc < 2) return 2;
    board_init_tables();
    if (!tt_init(2097152)) return 2;
    lim.info_fn = info;
    while (fgets(line, sizeof line, stdin)) {
        if (line[0] == '+') {
            HMove m = move_from_str(&b, line + 1);
            if (!m || !play_game_move(&b, m)) return 3;
            continue;
        }
        if (line[0] != '?') {
            tt_clear();
#ifdef RELEASE_PROBE
            memset(g_eval_tt, 0, sizeof g_eval_tt);
#endif
            search_clear_state();
            int load_only = line[0] == '!';
            if (!board_set_fen(&b, line + load_only)) return 4;
            if (load_only) continue;
        }
        lim.max_nodes = atoi(argv[1]);
        lim.max_depth = 0;
        if (line[0] == '?' && line[1] == ' ') {
            unsigned work;
            if (sscanf(line+2, "%u%d", &work, &lim.max_depth) != 2) return 6;
            lim.max_nodes = work;
        }
        search_go(&b, &lim, &res);
#ifdef NODE_VIEW
        if (argc != 3) return 5;
        FILE *f = fopen(argv[2], "wb");
        if (!f) return 5;
        fwrite(view_data, sizeof *view_data, res.nodes, f);
        fclose(f);
#endif

        for (unsigned i=0;i<64;i++) {
            const ReplyRow *r=&g_ctx.reply[i];
            for (int j=0;j<64;j++) {
                uint16_t x=(uint16_t)r->value[j];
                putc(x>>8,stderr);
                putc(x&255,stderr);
            }
            if (fwrite(r->tag,1,64,stderr)!=64) return 8;

            for (int j=0;j<16;j++) {
                uint16_t x=(uint16_t)r->upper[j];
                putc(x>>8,stderr);
                putc(x&255,stderr);
            }
        }
        move_to_str(res.best_move, move);
        printf("%s %d %d %u\n", move, res.score, res.depth, res.nodes);
    }
#ifdef AUDIT_PROOF
    audit_report();
#endif
#ifdef TRAFFIC_AUDIT
    traffic_report();
#endif
    tt_free();
    return 0;
}
