#define _POSIX_C_SOURCE 199309L
#include "board.h"
#include "movegen.h"
#include "eval.h"
#include "tt.h"
#include "book.h"
#include "search.h"

#ifdef HERACLES_HOST_WDL
#include "host_wdl.h"
#endif

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static uint32_t host_ms(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint32_t)(ts.tv_sec * 1000u + ts.tv_nsec / 1000000u);
}

static void uci_info_cb(int depth, Score score, uint32_t nodes,
                        uint32_t elapsed_ms, HMove best_move)
{
    char mbuf[8];
    uint32_t nps = elapsed_ms ? (uint32_t)(((uint64_t)nodes * 1000u) / elapsed_ms) : nodes * 1000u;
    move_to_str(best_move, mbuf);
    if (score > SCORE_MATE_IN_MAX) {
        int plies = SCORE_MATE - score;
        printf("info depth %d score mate %d nodes %u nps %u time %u pv %s\n",
               depth, (plies + 1) / 2, nodes, nps, elapsed_ms, mbuf);
    } else if (score < -SCORE_MATE_IN_MAX) {
        int plies = SCORE_MATE + score;
        printf("info depth %d score mate -%d nodes %u nps %u time %u pv %s\n",
               depth, (plies + 1) / 2, nodes, nps, elapsed_ms, mbuf);
    } else {
        printf("info depth %d score cp %d nodes %u nps %u time %u pv %s\n",
               depth, (int)score, nodes, nps, elapsed_ms, mbuf);
    }
    fflush(stdout);
}

typedef struct {
    const char *name;
    const char *fen;
    int         depth;
    uint64_t    expected;
} PerftCase;

static int run_perft_suite(void)
{
    static const PerftCase cases[] = {
        { "Startpos d1", "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", 1, 20 },
        { "Startpos d2", "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", 2, 400 },
        { "Startpos d3", "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", 3, 8902 },
        { "Startpos d4", "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", 4, 197281 },
        { "Startpos d5", "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", 5, 4865609 },
        { "Kiwipete d4", "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1", 4, 4085603 },
        { "Pos3 d5",     "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1", 5, 674624 },
        { "Pos4 d4",     "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1", 4, 422333 },
        { "Pos4m d4",    "r2q1rk1/pP1p2pp/Q4n2/bbp1p3/Np6/1B3NBn/pPPP1PPP/R3K2R b KQ - 0 1", 4, 422333 },
        { "Pos5 d4",     "rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8", 4, 2103487 },
        { "Pos6 d4",     "r4rk1/1pp1qppp/p1np1n2/2b1p1B1/2B1P1b1/P1NP1N2/1PP1QPPP/R4RK1 w - - 0 10", 4, 3894594 }
    };
    int n = (int)(sizeof(cases) / sizeof(cases[0]));
    int i, fail = 0;
    uint64_t total_nodes = 0;
    uint32_t t0 = host_ms();

    for (i = 0; i < n; i++) {
        Board b;
        uint32_t s0, dt;
        uint64_t got;
        board_set_fen(&b, cases[i].fen);
        s0 = host_ms();
        got = perft(&b, cases[i].depth);
        dt = host_ms() - s0;
        total_nodes += got;
        if (got == cases[i].expected) {
            printf("PASS %-14s depth=%d nodes=%llu (%ums)\n",
                   cases[i].name, cases[i].depth, (unsigned long long)got, dt);
        } else {
            printf("FAIL %-14s depth=%d got=%llu expected=%llu\n",
                   cases[i].name, cases[i].depth,
                   (unsigned long long)got, (unsigned long long)cases[i].expected);
            fail++;
        }
    }

    {
        uint32_t total_ms = host_ms() - t0;
        uint64_t nps = total_ms ? (total_nodes * 1000u / total_ms) : 0;
        printf("Perft suite: %d/%d passed, %llu total nodes in %ums (%llu NPS)\n",
               n - fail, n, (unsigned long long)total_nodes, total_ms, (unsigned long long)nps);
    }
    return fail ? 1 : 0;
}

static void run_bench(int depth)
{
    static const char *fens[] = {
        "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
        "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
        "r4rk1/1pp1qppp/p1np1n2/2b1p1B1/2B1P1b1/P1NP1N2/1PP1QPPP/R4RK1 w - - 0 10",
        "r1bq1rk1/pp2bppp/2n1pn2/2pp4/3P4/2PBPN2/PP1N1PPP/R1BQ1RK1 w - - 0 8",
        "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1"
    };
    int n = (int)(sizeof(fens) / sizeof(fens[0]));
    int i;
    uint64_t total_nodes = 0;
    uint32_t t0 = host_ms();

    for (i = 0; i < n; i++) {
        Board b;
        SearchLimits lim;
        SearchResult res;
        char mbuf[8];
        memset(&lim, 0, sizeof(lim));
        lim.max_depth = depth;
        lim.ticks_fn = host_ms;
        tt_clear();
        search_clear_state();
        board_set_fen(&b, fens[i]);
        search_go(&b, &lim, &res);
        move_to_str(res.best_move, mbuf);
        total_nodes += res.nodes;
        printf("bench[%d] d=%d best=%s score=%d nodes=%u (%ums)\n",
               i, res.depth, mbuf, (int)res.score, res.nodes, res.elapsed_ticks);
    }
    {
        uint32_t dt = host_ms() - t0;
        uint64_t nps = dt ? (total_nodes * 1000u / dt) : 0;
        printf("Bench total: %llu nodes in %ums (%llu NPS)\n",
               (unsigned long long)total_nodes, dt, (unsigned long long)nps);
    }
}

int main(int argc, char **argv)
{
    Board b;
    char line[4096];

    board_init_tables();
    tt_init(2u * 1024u * 1024u);
    board_set_startpos(&b);
#ifdef HERACLES_HOST_WDL
    host_wdl_init();
#endif

    if (argc > 1 && strcmp(argv[1], "perft") == 0) {
        int rc = run_perft_suite();
        tt_free();
        return rc;
    }
    if (argc > 1 && strcmp(argv[1], "bench") == 0) {
        int d = (argc > 2) ? atoi(argv[2]) : 7;
        run_bench(d);
        tt_free();
        return 0;
    }
    if (argc > 1 && strcmp(argv[1], "bookhash") == 0) {
        while (fgets(line, sizeof(line), stdin)) {
            char *bar = strchr(line, '|');
            if (!bar) continue;
            *bar = '\0';
            {
                char *mstr = bar + 1;
                size_t l;
                while (*mstr == ' ') mstr++;
                l = strlen(mstr);
                while (l > 0 && (mstr[l - 1] == '\n' || mstr[l - 1] == '\r' || mstr[l - 1] == ' ')) mstr[--l] = '\0';
                if (board_set_fen(&b, line)) {
                    HMove m = move_from_str(&b, mstr);
                    if (m != MV_NONE) {
                        printf("%08X %04X %04X\n", b.hash, (unsigned)legacy_book_tag(b.hash), (unsigned)m);
                    } else {
                        printf("NONE\n");
                    }
                } else {
                    printf("NONE\n");
                }
            }
        }
        tt_free();
        return 0;
    }

    while (fgets(line, sizeof(line), stdin)) {
        size_t len = strlen(line);
        while (len > 0 && (line[len - 1] == '\n' || line[len - 1] == '\r')) line[--len] = '\0';
        if (len == 0) continue;

        if (strcmp(line, "uci") == 0) {
            printf("id name Heracles 3.2\n");
            printf("id author Corban + Antigravity\n");
            printf("uciok\n");
            fflush(stdout);
        } else if (strcmp(line, "eval") == 0) {
            printf("eval %d\n", (int)eval_position(&b));
            fflush(stdout);
        } else if (strcmp(line, "book") == 0) {
            HMove bm = book_probe(&b);
            if (bm != MV_NONE) {
                char mbuf[8];
                move_to_str(bm, mbuf);
                printf("book %s (hash=%08X:%04X)\n", mbuf, b.hash, b.hash_hi);
            } else {
                printf("book none (hash=%08X:%04X)\n", b.hash, b.hash_hi);
            }
            fflush(stdout);
        } else if (strcmp(line, "isready") == 0) {
            printf("readyok\n");
            fflush(stdout);
        } else if (strcmp(line, "ucinewgame") == 0) {
            tt_clear();
            search_clear_state();
        } else if (strncmp(line, "position", 8) == 0) {
            char *p = line + 8;
            char *mp;
            while (*p == ' ') p++;
            mp = strstr(p, " moves ");
            if (mp) *mp = '\0';

            if (strncmp(p, "startpos", 8) == 0) {
                board_set_startpos(&b);
            } else if (strncmp(p, "fen ", 4) == 0) {
                board_set_fen(&b, p + 4);
            }

            if (mp) {
                char *tok = strtok(mp + 7, " ");
                while (tok) {
                    HMove m = move_from_str(&b, tok);
                    if (m != MV_NONE) play_game_move(&b, m);
                    tok = strtok(NULL, " ");
                }
            }
        } else if (strncmp(line, "go", 2) == 0) {
            SearchLimits lim;
            SearchResult res;
            uint32_t wtime = 0, btime = 0, winc = 0, binc = 0, movetime = 0;
            int depth = 0;
            char *tok = strtok(line + 2, " ");
            char mbuf[8];

            memset(&lim, 0, sizeof(lim));
            lim.ticks_fn = host_ms;
            lim.info_fn = uci_info_cb;

            while (tok) {
                if (strcmp(tok, "depth") == 0 && (tok = strtok(NULL, " "))) depth = atoi(tok);
                else if (strcmp(tok, "nodes") == 0 && (tok = strtok(NULL, " "))) lim.max_nodes = (uint32_t)strtoul(tok, NULL, 10);
                else if (strcmp(tok, "movetime") == 0 && (tok = strtok(NULL, " "))) movetime = (uint32_t)atoi(tok);
                else if (strcmp(tok, "wtime") == 0 && (tok = strtok(NULL, " "))) wtime = (uint32_t)atoi(tok);
                else if (strcmp(tok, "btime") == 0 && (tok = strtok(NULL, " "))) btime = (uint32_t)atoi(tok);
                else if (strcmp(tok, "winc") == 0 && (tok = strtok(NULL, " "))) winc = (uint32_t)atoi(tok);
                else if (strcmp(tok, "binc") == 0 && (tok = strtok(NULL, " "))) binc = (uint32_t)atoi(tok);
                tok = strtok(NULL, " ");
            }

            if (depth > 0) {
                lim.max_depth = depth;
            } else if (lim.max_nodes > 0) {
                /* node-limited search */
            } else if (movetime > 0) {
                lim.soft_ticks = movetime;
                lim.hard_ticks = movetime;
            } else {
                uint32_t mytime = (b.side == WHITE) ? wtime : btime;
                uint32_t myinc  = (b.side == WHITE) ? winc : binc;
                if (mytime > 0) {
                    uint32_t alloc = mytime / 28u + (myinc * 3u) / 4u;
                    if (alloc > mytime / 3u) alloc = mytime / 3u;
                    if (alloc < 20u) alloc = 20u;
                    lim.soft_ticks = alloc;
                    lim.hard_ticks = alloc * 2u;
                    if (lim.hard_ticks > mytime / 2u) lim.hard_ticks = mytime / 2u;
                } else {
                    lim.soft_ticks = 1000u;
                    lim.hard_ticks = 2000u;
                }
            }

            search_go(&b, &lim, &res);
            move_to_str(res.best_move, mbuf);
            printf("bestmove %s\n", mbuf);
            fflush(stdout);
        } else if (strcmp(line, "quit") == 0) {
            break;
        }
    }

    tt_free();
    return 0;
}
