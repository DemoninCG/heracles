/* R01. Signed producer IDs travel with values (including TT bounds), not
 * moves. Index 0 is unknown, terminal, non-neural or from before the fork. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "board.c"
#include "movegen.c"
#include "nnue.c"
#include "search.h"

enum { BYTES=2097152 };
#include "eval.c"
#include "tt.c"
#include "book.c"
#include "search.h"
#include "movegen.h"
#include "nnue.h"
#include "eval.h"
#include "tt.h"
#include "book.h"
#include <string.h>

#if defined(__GNUC__)
#define S_NOINLINE __attribute__((noinline))
#else
#define S_NOINLINE
#endif

#define MV_STRIDE 256

typedef uint8_t Cell;
static const uint8_t rc_first[] = {0, 0, 18, 36, 54, 72, 90, 0, 0, 108, 126, 144, 162, 180, 198, 0};
static const uint8_t rc_second[] = {0, 0, 3, 6, 9, 12, 15, 0, 0, 0, 3, 6, 9, 12, 15, 0};
static const int16_t rc_number[] = {1, 0, 2, 3};
static const uint8_t rc_next[] = {1, 1, 2, 3, 1, 1, 0, 2, 2, 2, 2, 3, 3, 3, 3, 3};

static inline int16_t rc_read(uint8_t cell,uint8_t first,uint8_t second)
{
    uint8_t delta=(uint8_t)(cell-(rc_first[first]+rc_second[second]));
    return delta<4 ? rc_number[delta] : 1;
}

static inline void rc_write(uint8_t *cell,uint8_t first,uint8_t second,int16_t bonus)
{
    uint8_t key=rc_first[first]+rc_second[second];
    uint8_t delta=(uint8_t)(*cell-key);
    int op=(bonus>0 ? 8 : 0) + ((bonus>=144 || bonus<=-144) ? 4 : 0);
    uint8_t off=rc_next[op+(delta<4 ? delta : 0)];
    *cell=off ? key+off : 0;
}

static void rc_age(uint8_t *cells)
{
    memset(cells,0,4096);
}
enum { ARMS=11 };
static const uint8_t transition[5][4]={{0,0,2,3},{0,0,1,2},{2,2,2,3},{3,3,3,3},{1,1,1,1}};
static const uint8_t kind[ARMS]={0,0,0,0,0,1,2,0,1,3,4};
static const uint8_t left[ARMS]={0,0,0,0,0,0,0,0,0,4,10};
static const uint8_t right[ARMS]={0,0,0,0,0,0,0,0,0,10,6};
static const int16_t readout[ARMS][4][4]={{{0,0,0,0}},{{0,0,0,0}},{{0,0,0,0}},{{576,-96,-144,-784}},{{576,-16,-144,-4000}},{{400,-400,-256,-400},{576,576,-1600,-576},{1024,-16,-4,-576},{576,400,-1024,-784}},{{1024,-576,0,-576},{400,-96,-144,-576},{1024,400,400,-1024},{1600,1600,-1024,-64}},{{400,256,16,-576}},{{400,64,-256,-2400},{576,-576,-1600,-576},{-4,-4,1600,576},{576,256,-96,-576}},{{576,-96,-96,-576},{400,256,-256,-64},{-32,576,-1,-16},{-4,-4,1600,576}},{{-4,-16,-1600,-2400},{400,64,576,-16},{0,-32,-96,-576},{576,256,-1024,-32}}};
static const int16_t expanded[ARMS][256]={{0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0},{0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0},{0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0},{576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784,576,-96,-144,-784},{576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000,576,-16,-144,-4000},{400,-400,-256,-400,400,-400,-256,-400,400,-400,-256,-400,400,-400,-256,-400,400,-400,-256,-400,400,-400,-256,-400,400,-400,-256,-400,400,-400,-256,-400,400,-400,-256,-400,400,-400,-256,-400,400,-400,-256,-400,400,-400,-256,-400,400,-400,-256,-400,400,-400,-256,-400,400,-400,-256,-400,400,-400,-256,-400,576,576,-1600,-576,576,576,-1600,-576,576,576,-1600,-576,576,576,-1600,-576,576,576,-1600,-576,576,576,-1600,-576,576,576,-1600,-576,576,576,-1600,-576,576,576,-1600,-576,576,576,-1600,-576,576,576,-1600,-576,576,576,-1600,-576,576,576,-1600,-576,576,576,-1600,-576,576,576,-1600,-576,576,576,-1600,-576,1024,-16,-4,-576,1024,-16,-4,-576,1024,-16,-4,-576,1024,-16,-4,-576,1024,-16,-4,-576,1024,-16,-4,-576,1024,-16,-4,-576,1024,-16,-4,-576,1024,-16,-4,-576,1024,-16,-4,-576,1024,-16,-4,-576,1024,-16,-4,-576,1024,-16,-4,-576,1024,-16,-4,-576,1024,-16,-4,-576,1024,-16,-4,-576,576,400,-1024,-784,576,400,-1024,-784,576,400,-1024,-784,576,400,-1024,-784,576,400,-1024,-784,576,400,-1024,-784,576,400,-1024,-784,576,400,-1024,-784,576,400,-1024,-784,576,400,-1024,-784,576,400,-1024,-784,576,400,-1024,-784,576,400,-1024,-784,576,400,-1024,-784,576,400,-1024,-784,576,400,-1024,-784},{1024,-576,0,-576,1024,-576,0,-576,1024,-576,0,-576,1024,-576,0,-576,400,-96,-144,-576,400,-96,-144,-576,400,-96,-144,-576,400,-96,-144,-576,1024,400,400,-1024,1024,400,400,-1024,1024,400,400,-1024,1024,400,400,-1024,1600,1600,-1024,-64,1600,1600,-1024,-64,1600,1600,-1024,-64,1600,1600,-1024,-64,1024,-576,0,-576,1024,-576,0,-576,1024,-576,0,-576,1024,-576,0,-576,400,-96,-144,-576,400,-96,-144,-576,400,-96,-144,-576,400,-96,-144,-576,1024,400,400,-1024,1024,400,400,-1024,1024,400,400,-1024,1024,400,400,-1024,1600,1600,-1024,-64,1600,1600,-1024,-64,1600,1600,-1024,-64,1600,1600,-1024,-64,1024,-576,0,-576,1024,-576,0,-576,1024,-576,0,-576,1024,-576,0,-576,400,-96,-144,-576,400,-96,-144,-576,400,-96,-144,-576,400,-96,-144,-576,1024,400,400,-1024,1024,400,400,-1024,1024,400,400,-1024,1024,400,400,-1024,1600,1600,-1024,-64,1600,1600,-1024,-64,1600,1600,-1024,-64,1600,1600,-1024,-64,1024,-576,0,-576,1024,-576,0,-576,1024,-576,0,-576,1024,-576,0,-576,400,-96,-144,-576,400,-96,-144,-576,400,-96,-144,-576,400,-96,-144,-576,1024,400,400,-1024,1024,400,400,-1024,1024,400,400,-1024,1024,400,400,-1024,1600,1600,-1024,-64,1600,1600,-1024,-64,1600,1600,-1024,-64,1600,1600,-1024,-64},{400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576,400,256,16,-576},{400,64,-256,-2400,400,64,-256,-2400,400,64,-256,-2400,400,64,-256,-2400,400,64,-256,-2400,400,64,-256,-2400,400,64,-256,-2400,400,64,-256,-2400,400,64,-256,-2400,400,64,-256,-2400,400,64,-256,-2400,400,64,-256,-2400,400,64,-256,-2400,400,64,-256,-2400,400,64,-256,-2400,400,64,-256,-2400,576,-576,-1600,-576,576,-576,-1600,-576,576,-576,-1600,-576,576,-576,-1600,-576,576,-576,-1600,-576,576,-576,-1600,-576,576,-576,-1600,-576,576,-576,-1600,-576,576,-576,-1600,-576,576,-576,-1600,-576,576,-576,-1600,-576,576,-576,-1600,-576,576,-576,-1600,-576,576,-576,-1600,-576,576,-576,-1600,-576,576,-576,-1600,-576,-4,-4,1600,576,-4,-4,1600,576,-4,-4,1600,576,-4,-4,1600,576,-4,-4,1600,576,-4,-4,1600,576,-4,-4,1600,576,-4,-4,1600,576,-4,-4,1600,576,-4,-4,1600,576,-4,-4,1600,576,-4,-4,1600,576,-4,-4,1600,576,-4,-4,1600,576,-4,-4,1600,576,-4,-4,1600,576,576,256,-96,-576,576,256,-96,-576,576,256,-96,-576,576,256,-96,-576,576,256,-96,-576,576,256,-96,-576,576,256,-96,-576,576,256,-96,-576,576,256,-96,-576,576,256,-96,-576,576,256,-96,-576,576,256,-96,-576,576,256,-96,-576,576,256,-96,-576,576,256,-96,-576,576,256,-96,-576},{576,-96,-96,-576,576,-96,-96,-576,576,-96,-96,-576,576,-96,-96,-576,400,256,-256,-64,400,256,-256,-64,400,256,-256,-64,400,256,-256,-64,576,-96,-96,-576,576,-96,-96,-576,576,-96,-96,-576,576,-96,-96,-576,400,256,-256,-64,400,256,-256,-64,400,256,-256,-64,400,256,-256,-64,576,-96,-96,-576,576,-96,-96,-576,576,-96,-96,-576,576,-96,-96,-576,400,256,-256,-64,400,256,-256,-64,400,256,-256,-64,400,256,-256,-64,576,-96,-96,-576,576,-96,-96,-576,576,-96,-96,-576,576,-96,-96,-576,400,256,-256,-64,400,256,-256,-64,400,256,-256,-64,400,256,-256,-64,-32,576,-1,-16,-32,576,-1,-16,-32,576,-1,-16,-32,576,-1,-16,-4,-4,1600,576,-4,-4,1600,576,-4,-4,1600,576,-4,-4,1600,576,-32,576,-1,-16,-32,576,-1,-16,-32,576,-1,-16,-32,576,-1,-16,-4,-4,1600,576,-4,-4,1600,576,-4,-4,1600,576,-4,-4,1600,576,576,-96,-96,-576,576,-96,-96,-576,576,-96,-96,-576,576,-96,-96,-576,400,256,-256,-64,400,256,-256,-64,400,256,-256,-64,400,256,-256,-64,576,-96,-96,-576,576,-96,-96,-576,576,-96,-96,-576,576,-96,-96,-576,400,256,-256,-64,400,256,-256,-64,400,256,-256,-64,400,256,-256,-64},{-4,-16,-1600,-2400,400,64,576,-16,400,64,576,-16,-4,-16,-1600,-2400,-4,-16,-1600,-2400,400,64,576,-16,400,64,576,-16,-4,-16,-1600,-2400,-4,-16,-1600,-2400,400,64,576,-16,400,64,576,-16,-4,-16,-1600,-2400,-4,-16,-1600,-2400,400,64,576,-16,400,64,576,-16,-4,-16,-1600,-2400,0,-32,-96,-576,576,256,-1024,-32,576,256,-1024,-32,0,-32,-96,-576,0,-32,-96,-576,576,256,-1024,-32,576,256,-1024,-32,0,-32,-96,-576,0,-32,-96,-576,576,256,-1024,-32,576,256,-1024,-32,0,-32,-96,-576,0,-32,-96,-576,576,256,-1024,-32,576,256,-1024,-32,0,-32,-96,-576,-4,-16,-1600,-2400,400,64,576,-16,400,64,576,-16,-4,-16,-1600,-2400,-4,-16,-1600,-2400,400,64,576,-16,400,64,576,-16,-4,-16,-1600,-2400,-4,-16,-1600,-2400,400,64,576,-16,400,64,576,-16,-4,-16,-1600,-2400,-4,-16,-1600,-2400,400,64,576,-16,400,64,576,-16,-4,-16,-1600,-2400,0,-32,-96,-576,576,256,-1024,-32,576,256,-1024,-32,0,-32,-96,-576,0,-32,-96,-576,576,256,-1024,-32,576,256,-1024,-32,0,-32,-96,-576,0,-32,-96,-576,576,256,-1024,-32,576,256,-1024,-32,0,-32,-96,-576,0,-32,-96,-576,576,256,-1024,-32,576,256,-1024,-32,0,-32,-96,-576}};
/* R22. Cross-check the packed state and compact readout against explicit
 * tags, logical states and the fully expanded truth table. Host only. */
static int arm, queries, less, more;
static uint8_t shadow_tag[4096], shadow_state[4096];

static void update_both(Cell *cells, Cell *at, uint8_t first, uint8_t second, int bonus)
{
    int i=(int)(at-cells), tag=16*first+second;
    assert(i>=0 && i<4096 && (first>>3)!=(second>>3));
    int before=shadow_tag[i]==tag ? shadow_state[i] : 1;
    int letter=(bonus>0)*2+(abs(bonus)>=144);
    shadow_tag[i]=(uint8_t)tag;
    shadow_state[i]=transition[letter][before];
    rc_write(at,first,second,(int16_t)bonus);
    assert(rc_read(*at,first,second)==shadow_state[i]);
}

static int bounded(int x,int cap)
{
    return x<0 ? 0 : x>cap ? cap : x;
}

static int lookup(Cell *cells, Cell *at, int first, int second, int depth,
                  int h, int r, int *expected)
{
    int cap=depth-2, i=(int)(at-cells);
    int state=rc_read(*at,first,second);
    int history=(h>=0)+(h>0)+(h>=144);
    int base=bounded(r-(h>>11),cap);
    int k=base>3 ? 3 : base;
    int row=0;
    switch (kind[arm]) {
        case 0: break;
        case 1: row=history; break;
        case 2: row=state; break;
        case 3: case 4:
            row=2*((left[arm]>>history)&1)
                +((right[arm]>>(kind[arm]==3 ? state : k))&1);
            break;
        default: assert(0);
    }
    int value=readout[arm][row][depth-3];
    int logical=shadow_tag[i]==first*16+second ? shadow_state[i] : 1;
    int reference=h<0 ? 0 : h==0 ? 1 : h<144 ? 2 : 3;
    int original=bounded(r-(h>=0 ? h/2048 : -((-h+2047)/2048)),cap);
    int v=expanded[arm][64*reference+16*logical+4*(original<3 ? original : 3)+depth-3];
    assert(state==logical && history==reference && base==original && value==v);
    int t=h+4*v;
    *expected=bounded(r-(t>=0 ? t/2048 : -((-t+2047)/2048)),cap);
    queries++;
    less+=*expected<base;
    more+=*expected>base;
    return value;
}


typedef struct {
    SearchLimits lim;
    uint32_t     start_ticks;
    uint32_t     nodes;
    int          stopped;
    HMove        killers[MAX_PLY][2];
    HMove        countermove[2][64][64];
    int16_t      history[2][64][64];
    int16_t      cap_hist[16][64][8]; /* [att_pc 0..15][to64][vic_pt 0..7] = 16 KB, power-of-2 stride! */
    Score        eval_stack[MAX_PLY];
    HMove        move_stack[MAX_PLY];
    HMove        child_best[MAX_PLY]; /* Best move returned by child (for NMP threat-escape!) */
    Score        last_move_score;     /* Previous turn root score (for score-trend TM) */
    HMove        root_best;
    Score        root_score;
    HMove        root_best_ok;
    Score        root_score_ok;
    uint32_t     root_best_nodes;
    int          root_depth;
    HMove        mv_buf[MAX_PLY][MV_STRIDE];
    int16_t      sc_buf[MAX_PLY][MV_STRIDE];
    Cell         reply[4096];
} SearchCtx;

/* Zero-MUL lookup tables for hot search margins on Motorola 68000 (70-cyc MULS -> 14-cyc LUT!) */
static const int16_t RFP_MARGIN[7]     = { 0, 75, 150, 225, 300, 375, 450 };
static const int16_t RAZOR_MARGIN[3]   = { 150, 300, 450 };
static const int16_t FUT_MARGIN[5]     = { 90, 200, 310, 420, 530 };
static const int16_t HIST_PRUNE_LIM[4] = { 0, -1500, -3000, -4500 };
static const int16_t SEE_Q_MARGIN[5]   = { 0, -50, -100, -150, -200 };
static const int16_t SEE_C_MARGIN[5]   = { 0, -80, -160, -240, -320 };
static const int16_t LAZY_PAD[5]       = { 450, 510, 570, 630, 690 };
static const int16_t LMP_IMP[5]        = { 3, 4, 7, 12, 19 };
static const int16_t LMP_NOIMP[5]      = { 2, 3, 4, 7, 10 };
static const int16_t HIST_BONUS[16]    = {
    0, 16, 64, 144, 256, 400, 576, 784, 1024, 1200, 1200, 1200, 1200, 1200, 1200, 1200
};
static const uint8_t NMP_BASE_R[32]    = {
    3,3,3, 4,4,4, 5,5,5, 6,6,6, 7,7,7, 8,8,8, 9,9,9, 10,10,10, 11,11,11, 12,12,12, 13,13
};

static SearchCtx g_ctx;

/* Precomputed LMR reduction table [depth 0..63][move_idx 0..63] */
static uint8_t LMR_TBL[64][64];
static int lmr_ready = 0;

static int16_t ilog256(int x)
{
    static const int16_t LN256[64] = {
          0,    0,  177,  281,  355,  412,  459,  498,
        532,  562,  589,  614,  636,  657,  676,  693,
        710,  725,  740,  754,  767,  779,  791,  803,
        814,  824,  834,  844,  853,  862,  871,  879,
        887,  895,  903,  910,  917,  924,  931,  938,
        944,  951,  957,  963,  969,  975,  980,  986,
        991,  996, 1002, 1007, 1012, 1017, 1021, 1026,
       1031, 1035, 1040, 1044, 1049, 1053, 1057, 1061
    };
    if (x < 1) return 0;
    if (x > 63) x = 63;
    return LN256[x];
}

static void init_lmr_table(void)
{
    int d, m;
    if (lmr_ready) return;
    lmr_ready = 1;
    for (d = 0; d < 64; d++) {
        for (m = 0; m < 64; m++) {
            if (d < 3 || m < 2) {
                LMR_TBL[d][m] = 0;
            } else {
                int32_t prod = (int32_t)ilog256(d) * (int32_t)ilog256(m);
                int32_t r = (192 + (prod / 576)) >> 8;
                if (r < 1) r = 1;
                if (r > d - 2) r = d - 2;
                LMR_TBL[d][m] = (uint8_t)r;
            }
        }
    }
}

void search_clear_state(void)
{
    init_lmr_table();
    memset(g_ctx.killers, 0, sizeof(g_ctx.killers));
    memset(g_ctx.countermove, 0, sizeof(g_ctx.countermove));
    memset(g_ctx.history, 0, sizeof(g_ctx.history));
    memset(g_ctx.reply, 0, sizeof(g_ctx.reply));
    memset(g_ctx.cap_hist, 0, sizeof(g_ctx.cap_hist));
    g_ctx.last_move_score = SCORE_NONE;
}

void search_alloc_time(uint32_t rem_ticks, uint32_t inc_ticks, int moves_to_go,
                       uint32_t fixed_ticks, uint32_t *out_soft, uint32_t *out_hard)
{
    uint32_t soft, hard;

    if (fixed_ticks > 0u) {
        /* Fixed time per move: soft = 125% so 72% predictive cutoff spends ~90% of budget */
        soft = fixed_ticks + (fixed_ticks >> 2);
        hard = fixed_ticks;
        if (soft < 12u) soft = 12u;
        if (hard < 12u) hard = 12u;
    } else if (moves_to_go > 0) {
        /* Cyclic tournament clock (e.g., 40/2): reserve safety margin and divide evenly */
        uint32_t buf = rem_ticks >> 4;
        uint32_t usable;
        if (buf > 120u) buf = 120u;
        usable = (rem_ticks > buf) ? (rem_ticks - buf) : rem_ticks;
        soft = usable / (uint32_t)(moves_to_go + 2) + (inc_ticks * 3u) / 4u;
        hard = soft * 2u;
        if (hard > (usable * 3u) / 5u) hard = (usable * 3u) / 5u;
        if (soft < 12u) soft = 12u;
        if (hard < soft) hard = soft;
    } else {
        /* Sudden death / Fischer clock (e.g., Game/15m) */
        uint32_t max_soft = (rem_ticks * 35u) / 100u;
        uint32_t max_hard = (rem_ticks * 65u) / 100u;
        soft = rem_ticks / 26u + (inc_ticks * 3u) / 4u;
        if (soft > max_soft) soft = max_soft;
        if (soft < 12u) soft = 12u;
        hard = soft * 2u;
        if (hard > max_hard) hard = max_hard;
        if (hard < 18u) hard = 18u;
        if (hard < soft) hard = soft;
    }

    if (out_soft) *out_soft = soft;
    if (out_hard) *out_hard = hard;
}

static S_NOINLINE void check_time_slow(void)
{
    if (g_ctx.lim.max_nodes && g_ctx.nodes >= g_ctx.lim.max_nodes) {
        g_ctx.stopped = 1;
        return;
    }
    if (g_ctx.lim.hard_ticks && g_ctx.lim.ticks_fn) {
        uint32_t elapsed = g_ctx.lim.ticks_fn() - g_ctx.start_ticks;
        if (elapsed >= g_ctx.lim.hard_ticks) {
            g_ctx.stopped = 1;
            return;
        }
    }
    if ((g_ctx.nodes & 511u) == 0 && g_ctx.lim.poll_fn && g_ctx.lim.poll_fn()) {
        g_ctx.stopped = 1;
    }
}

/* Every entry charges once. No recursive call is made after a stop.
 * On the Plus, only commit complete blocks of 64. The slow path always
 * sees an exact count; other readers include the pending block. */
#ifdef __m68k__
uint8_t pulse_phase;
static inline __attribute__((always_inline)) int charge_node(void)
{
    __asm__ goto ("subq.b #1,pulse_phase\n\tbeq.w %l[poll]" : : : "cc", "memory" : poll);
    return 0;
poll:
    pulse_phase = 64;
    g_ctx.nodes += 64u;
    check_time_slow();
    return g_ctx.stopped;
}

static inline uint32_t node_count(void) { return g_ctx.nodes + (64u - pulse_phase); }
#else
static inline int charge_node(void)
{
    if ((++g_ctx.nodes & 63u) == 0) check_time_slow();
    return g_ctx.stopped;
}

static inline uint32_t node_count(void) { return g_ctx.nodes; }
#endif

static inline void save_bound(const Board *b, HMove m, Score s, int depth, uint8_t flag, int ply)
{
#ifdef __m68k__
    extern void imprint(const Board *, HMove, Score, uint16_t, uint16_t);
    imprint(b, m, s, (uint16_t)((depth << 8) | flag), (uint16_t)ply);
#else
    tt_store(b->hash, b->hash_hi, m, s, depth, flag, ply);
#endif
}

/* History gravity update using 16-bit MULS.W on 68000 */
static inline void update_history(int16_t *h, int16_t bonus)
{
    int16_t hv = *h;
    int16_t abs_b = (bonus < 0) ? (int16_t)(-bonus) : bonus;
    int32_t val = (int32_t)hv + (int32_t)bonus - (((int32_t)hv * abs_b) >> 13);
    if (val > 8000) val = 8000;
    else if (val < -8000) val = -8000;
    *h = (int16_t)val;
}


static int is_insufficient_material(const Board *b)
{
    if (b->pwcount[WHITE] || b->pwcount[BLACK]) return 0;
    {
        int total = (int)b->npcount[WHITE] + (int)b->npcount[BLACK];
        if (total == 2) return 1;
        if (total == 3) {
            int c = (b->npcount[WHITE] == 2) ? WHITE : BLACK;
            uint8_t pt = PC_TYPE(b->sq[b->nplist[c][1]]);
            if (pt == PT_KNIGHT || pt == PT_BISHOP) return 1;
        }
    }
    return 0;
}

static inline int16_t score_tactical(const Board *b, HMove m)
{
    int16_t sc = 0;
    if (MV_IS_CAP(m)) {
        uint8_t att_pc = b->sq[MV_FROM88(m)];
        uint8_t att_pt = PC_TYPE(att_pc);
        uint8_t to88   = MV_TO88(m);
        uint8_t vic_pt = (MV_FLAGS(m) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[to88]);
        sc = (int16_t)(((int16_t)vic_pt << 8) - ((int16_t)att_pt << 3));
        sc = (int16_t)(sc + (g_ctx.cap_hist[att_pc][SQ64_TBL[to88]][vic_pt] >> 5));
    }
    if (MV_IS_PROMO(m)) {
        sc = (int16_t)(sc + (int16_t)((int16_t)MV_PROMO_PT(m) << 8));
    }
    return sc;
}

#ifdef __m68k__
extern HMove    pick_best_move_m68k(HMove *moves, int16_t *scores, int n, int start);
extern uint32_t score_quiets_part_m68k(HMove *moves, int16_t *scores, int cnt, const int16_t *hist_us);
#define pick_best_move pick_best_move_m68k
#define score_quiets_part score_quiets_part_m68k
#else
static inline HMove pick_best_move(HMove *moves, int16_t *scores, int n, int start)
{
    int best_i = start;
    int16_t best_s = scores[start];
    int i;
    HMove tmp_m;
    int16_t tmp_s;

    for (i = start + 1; i < n; i++) {
        if (scores[i] > best_s) {
            best_s = scores[i];
            best_i = i;
        }
    }
    if (best_i != start) {
        tmp_m = moves[start]; moves[start] = moves[best_i]; moves[best_i] = tmp_m;
        tmp_s = scores[start]; scores[start] = scores[best_i]; scores[best_i] = tmp_s;
    }
    return moves[start];
}

static uint32_t score_quiets_part(HMove *moves, int16_t *scores, int cnt, const int16_t *hist_us)
{
    int pos_end = 0;
    int neg_start = cnt;
    int i = 0;
    while (i < neg_start) {
        HMove qm = moves[i];
        int16_t sc = hist_us[(MV_FROM64(qm) << 6) | MV_TO64(qm)];
        if (sc > 0) {
            if (i != pos_end) {
                moves[i] = moves[pos_end];
                moves[pos_end] = qm;
            }
            scores[pos_end++] = sc;
            i++;
        } else if (sc < 0) {
            neg_start--;
            moves[i] = moves[neg_start];
            moves[neg_start] = qm;
            scores[neg_start] = sc;
        } else {
            i++;
        }
    }
    return ((uint32_t)neg_start << 16) | (uint32_t)pos_end;
}
#endif

/* Both entry points share the first four arguments. On the 68000 the
 * two following words alias Q's mode. Only unchecked depth zero (never
 * a root) can skip the large alpha-beta frame. Checked nodes may extend. */
S_NOINLINE Score ab_entry(Board *, Score, Score, int, int16_t, int16_t, int);
S_NOINLINE Score q_entry(Board *, Score, Score, int, int);
#ifdef __m68k__
extern Score via_gate(Board *, Score, Score, int, int16_t, int16_t, int);
#else
static inline Score via_gate(Board *b, Score a, Score z, int ply, int16_t d, int16_t check, int allow)
{
    if (!d && !check) return q_entry(b, a, z, ply, 0);
    return ab_entry(b, a, z, ply, d, check, allow);
}
#endif

/* Modes 1 and 2 are make_move_search's legal / gives-check results. */
Score q_entry(Board *b, Score alpha, Score beta, int ply, int mode)
{
    int q_in_chk = mode == 2;
    Score stand_pat = -SCORE_INF, best = -SCORE_INF, sc;
    Score orig_alpha = alpha;
    TTEntry *tte;
    HMove tt_move = MV_NONE;
    HMove best_move = MV_NONE;
    HMove *moves;
    int16_t *scores;
    int n, i, legal = 0;
    Undo u;

    if (!mode) {
        /* Preserve AB's first poll, early returns and mate clamp. The Q
         * window starts AFTER the clamp, and Q still has its own poll. */
        if (charge_node()) return 0;
        if (is_repetition_or_fifty(b) || is_insufficient_material(b)) return 0;
        Score mate_lo = (Score)(-SCORE_MATE + ply);
        Score mate_hi = (Score)(SCORE_MATE - ply - 1);
        if (alpha < mate_lo) alpha = mate_lo;
        if (beta > mate_hi) beta = mate_hi;
        if (alpha >= beta) return alpha;
        if (ply >= MAX_PLY - 1) return eval_position(b);
        orig_alpha = alpha;
    }
    if (charge_node()) return 0;

    if (ply >= MAX_PLY - 1) return eval_position(b);

    tte = tt_probe(b->hash, b->hash_hi);
    if (tte) {
        Score ts = tt_score_to_search(tte->score, ply);
        uint8_t fl = TT_FLAG(tte);
        tt_move = tte->move;
        if (fl == TT_EXACT) return ts;
        if (fl == TT_LOWER && ts >= beta) return ts;
        if (fl == TT_UPPER && ts <= alpha) return ts;
    }

    moves  = g_ctx.mv_buf[ply];
    scores = g_ctx.sc_buf[ply];

    if (q_in_chk) {
        if (is_repetition_or_fifty(b)) return 0;
        n = movegen_all(b, moves);
        if (n == 0) return (Score)(-SCORE_MATE + ply);
        if (n > 1) {
            uint8_t us = b->side;
            for (i = 0; i < n; i++) {
                HMove m = moves[i];
                if (m == tt_move) scores[i] = 30000;
                else if (MV_IS_TACTICAL(m)) scores[i] = (int16_t)(16000 + score_tactical(b, m));
                else scores[i] = g_ctx.history[us][MV_FROM64(m)][MV_TO64(m)];
            }
        }
    } else {
        stand_pat = eval_position_lazy(b, alpha, beta);
        if (stand_pat >= beta) return stand_pat;
        if (stand_pat > alpha) alpha = stand_pat;
        best = stand_pat;

        /* Fast path: try tactical TT move BEFORE generating all captures! */
        if (tt_move != MV_NONE && MV_IS_TACTICAL(tt_move) && is_pseudo_legal(b, tt_move)) {
            int ok_tt = 1;
            if (!MV_IS_PROMO(tt_move)) {
                uint8_t vic_pt = (MV_FLAGS(tt_move) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(tt_move)]);
                if (stand_pat + PIECE_VAL_MG[vic_pt] + 180 < alpha) {
                    ok_tt = 0;
                } else {
                    uint8_t att_pt = PC_TYPE(b->sq[MV_FROM88(tt_move)]);
                    if (vic_pt < att_pt && !see_ge(b, tt_move, 0)) ok_tt = 0;
                }
            }
            if (ok_tt) {
                int mk = make_move_search(b, tt_move, &u, 0);
                if (mk) {
                    sc = (Score)(-q_entry(b, (Score)(-beta), (Score)(-alpha), ply + 1, mk));
                    unmake_move(b, &u);
                    if (g_ctx.stopped) return 0;
                    if (sc > best) {
                        best = sc;
                        best_move = tt_move;
                        if (sc > alpha) {
                            alpha = sc;
                            if (alpha >= beta) {
                                save_bound(b, best_move, best, 0, TT_LOWER, ply);
                                return best;
                            }
                        }
                    }
                }
            }
        }

        {
            /* Determine minimum victim piece type that could possibly beat alpha (delta filter!) */
            int16_t need = (int16_t)(alpha - stand_pat - 180);
            int min_vic = PT_PAWN;
            if (need > PIECE_VAL_MG[PT_QUEEN])      min_vic = PT_KING;  /* promos only! */
            else if (need > PIECE_VAL_MG[PT_ROOK])  min_vic = PT_QUEEN;
            else if (need > PIECE_VAL_MG[PT_BISHOP]) min_vic = PT_ROOK;
            else if (need > PIECE_VAL_MG[PT_PAWN])  min_vic = PT_KNIGHT;

            n = movegen_tactical_q(b, moves, min_vic);
        }
        if (n == 0) return best;

        if (n > 1) {
            for (i = 0; i < n; i++) {
                scores[i] = (moves[i] == tt_move) ? -30000 : score_tactical(b, moves[i]);
            }
        }
    }

    for (i = 0; i < n; i++) {
        HMove m = (n > 1) ? pick_best_move(moves, scores, n, i) : moves[0];
        if (!q_in_chk && m == tt_move) continue;

        if (!q_in_chk && !MV_IS_PROMO(m)) {
            uint8_t vic_pt = (MV_FLAGS(m) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(m)]);
            if (stand_pat + PIECE_VAL_MG[vic_pt] + 180 < alpha) continue;
            {
                uint8_t att_pt = PC_TYPE(b->sq[MV_FROM88(m)]);
                if (vic_pt < att_pt && !see_ge(b, m, 0)) continue;
            }
        }

        {
            int mk = make_move_search(b, m, &u, q_in_chk);
            if (!mk) continue;
            legal++;
            sc = (Score)(-q_entry(b, (Score)(-beta), (Score)(-alpha), ply + 1, mk));
        }
        unmake_move(b, &u);

        if (g_ctx.stopped) return 0;
        if (sc > best) {
            best = sc;
            best_move = m;
            if (sc > alpha) {
                alpha = sc;
                if (alpha >= beta) {
                    save_bound(b, best_move, best, 0, TT_LOWER, ply);
                    return best;
                }
            }
        }
    }

    if (q_in_chk && legal == 0) {
        return (Score)(-SCORE_MATE + ply);
    }

    if (best > orig_alpha) {
        save_bound(b, best_move, best, 0, TT_EXACT, ply);
    }
    return best;
}

/* Staged MovePicker helper for alphabeta */
enum {
    STG_TT = 0,
    STG_GEN_TACT,
    STG_GOOD_TACT,
    STG_KILLER0,
    STG_KILLER1,
    STG_COUNTERMOVE,
    STG_GEN_QUIET,
    STG_QUIET,
    STG_BAD_TACT,
    STG_DONE
};

Score ab_entry(Board *b, Score alpha, Score beta, int ply, int16_t depth, int16_t in_chk, int allow_null)
{
    int pv_node = (beta - alpha > 1);
    int improving, mate_threat = 0;
    Score orig_alpha = alpha;
    Score static_eval, eval;
    TTEntry *tte;
    HMove tt_move = MV_NONE;
    HMove best_move = MV_NONE;
    HMove k0 = MV_NONE, k1 = MV_NONE, cm = MV_NONE;
    Score best_score = -SCORE_INF;
    HMove *moves = g_ctx.mv_buf[ply];
    int16_t *scores = g_ctx.sc_buf[ply];
    HMove bad_caps[32];
    int n_bad = 0, bad_i = 0;
    HMove quiets_tried[64];
    int n_quiets = 0;
    HMove tacts_tried[32];
    uint8_t tacts_att[32];
    uint8_t tacts_vic[32];
    int n_tacts = 0;
    Cell *row = NULL;
    uint8_t prior = 0;
    int eligible;
    int stage = STG_TT;
    int idx = 0, cnt = 0;
    int q_pos_end = 0, q_neg_start = 0, q_spec_end = 0;
    int legal = 0;
    int skip_quiets = 0;
    uint8_t threat_sq = SQ_NONE;
    Undo u;

    if (charge_node()) return 0;

    if (ply > 0) {
        if (is_repetition_or_fifty(b) || is_insufficient_material(b)) return 0;
        {
            Score mate_lo = (Score)(-SCORE_MATE + ply);
            Score mate_hi = (Score)(SCORE_MATE - ply - 1);
            if (alpha < mate_lo) alpha = mate_lo;
            if (beta > mate_hi) beta = mate_hi;
            if (alpha >= beta) return alpha;
        }
    }

    if (ply >= MAX_PLY - 1) return eval_position(b);

    if (in_chk && ply < g_ctx.root_depth * 2) depth++;

    if (depth <= 0) {
        return q_entry(b, alpha, beta, ply, in_chk + 1);
    }

    if (ply + 1 < MAX_PLY) {
        g_ctx.killers[ply + 1][0] = MV_NONE;
        g_ctx.killers[ply + 1][1] = MV_NONE;
    }

    tte = tt_probe(b->hash, b->hash_hi);
    if (tte) {
        tt_move = tte->move;
        if (ply > 0 && !pv_node && tte->depth >= depth) {
            Score ts = tt_score_to_search(tte->score, ply);
            uint8_t fl = TT_FLAG(tte);
            if (fl == TT_EXACT) return ts;
            if (fl == TT_LOWER && ts >= beta) return ts;
            if (fl == TT_UPPER && ts <= alpha) return ts;
        }
    }

    if (in_chk) {
        static_eval = SCORE_NONE;
        eval = SCORE_NONE;
        g_ctx.eval_stack[ply] = SCORE_NONE;
        improving = 0;
    } else {
        int was_lazy = 0;
        if (!pv_node && depth <= 4 && b->phase > 4) {
            int16_t mat_stm = (b->side == WHITE) ? b->mat : (int16_t)(-b->mat);
            int16_t pad = LAZY_PAD[depth];
            if (mat_stm >= beta + pad || mat_stm <= alpha - pad) {
                static_eval = (Score)mat_stm;
                was_lazy = 1;
            }
        }
        if (!was_lazy) {
            static_eval = eval_position(b);
            g_ctx.eval_stack[ply] = static_eval;
            improving = (ply >= 2 && g_ctx.eval_stack[ply - 2] != SCORE_NONE &&
                         static_eval > g_ctx.eval_stack[ply - 2]);
        } else {
            g_ctx.eval_stack[ply] = SCORE_NONE;
            improving = 0;
        }
        eval = static_eval;
        if (tte) {
            Score ts = tt_score_to_search(tte->score, ply);
            uint8_t fl = TT_FLAG(tte);
            if (fl == TT_EXACT || (fl == TT_LOWER && ts > eval) || (fl == TT_UPPER && ts < eval)) {
                eval = ts;
            }
        }
    }

    /* Whole-node pruning (ZERO MULS on 68000!) */
    if (!pv_node && !in_chk) {
        if (depth <= 6 && beta < SCORE_MATE_IN_MAX && beta > -SCORE_MATE_IN_MAX) {
            int16_t rfp_margin = (int16_t)(RFP_MARGIN[depth] - (improving ? 20 : 0));
            if (eval - rfp_margin >= beta) {
                return eval;
            }
        }

        if (depth <= 2 && alpha > -SCORE_MATE_IN_MAX && eval + RAZOR_MARGIN[depth] <= alpha) {
            Score qsc = q_entry(b, alpha, beta, ply, 1);
            if (g_ctx.stopped) return 0;
            if (qsc <= alpha) return qsc;
        }

        if (allow_null && depth >= 3 && eval >= beta && has_non_pawn_material(b, b->side)) {
            int extra = (eval - beta) >> 8;
            int R;
            int nd;
            Score nsc;
            if (extra > 3) extra = 3;
            R = (int)NMP_BASE_R[depth < 32 ? depth : 31] + extra;
            nd = depth - 1 - R;
            if (nd < 0) nd = 0;

            g_ctx.move_stack[ply] = MV_NONE;
            g_ctx.child_best[ply + 1] = MV_NONE;
            make_null_move(b, &u);
            nsc = (Score)(-via_gate(b, (Score)(-beta), (Score)(-beta + 1), ply + 1, nd, 0, 0));
            unmake_null_move(b, &u);

            if (g_ctx.stopped) return 0;
            if (nsc >= beta) {
                if (nsc >= SCORE_MATE_IN_MAX) nsc = beta;
                return nsc;
            }
            if (g_ctx.child_best[ply + 1] != MV_NONE) {
                threat_sq = MV_TO88(g_ctx.child_best[ply + 1]);
            }
            if (nsc <= -SCORE_MATE_IN_MAX) {
                mate_threat = 1;
            }
        }
    }

    /* IIR */
    if (depth >= 4 && tt_move == MV_NONE) {
        depth--;
    }

    k0 = g_ctx.killers[ply][0];
    k1 = g_ctx.killers[ply][1];
    if (ply > 0 && g_ctx.move_stack[ply - 1] != MV_NONE) {
        HMove pm = g_ctx.move_stack[ply - 1];
        cm = g_ctx.countermove[b->side ^ 1u][MV_FROM64(pm)][MV_TO64(pm)];
        row = g_ctx.reply + (MV_TO64(pm) << 6);
        prior = b->sq[MV_TO88(pm)];
    }
    eligible = row && !pv_node && !in_chk && depth <= 6 &&
                 beta < SCORE_MATE_IN_MAX && beta > -SCORE_MATE_IN_MAX;

    /* Staged move loop */
    for (;;) {
        HMove m = MV_NONE;
        int is_bad_cap = 0;
        int16_t m_hist = 0;
        int have_hist = 0;

        /* Pick next move from current stage */
        while (m == MV_NONE) {
            if (stage == STG_TT) {
                stage = STG_GEN_TACT;
                if (tt_move != MV_NONE && is_pseudo_legal(b, tt_move)) {
                    m = tt_move;
                }
            } else if (stage == STG_GEN_TACT) {
                int j;
                cnt = movegen_tactical(b, moves);
                for (j = 0; j < cnt; j++) {
                    scores[j] = score_tactical(b, moves[j]);
                }
                idx = 0;
                stage = STG_GOOD_TACT;
            } else if (stage == STG_GOOD_TACT) {
                if (idx >= cnt) {
                    stage = STG_KILLER0;
                } else {
                    HMove cand = pick_best_move(moves, scores, cnt, idx++);
                    if (cand == tt_move) continue;
                    /* Lazy SEE: only check when victim < attacker and not promotion */
                    if (!MV_IS_PROMO(cand)) {
                        uint8_t att_pt = PC_TYPE(b->sq[MV_FROM88(cand)]);
                        uint8_t vic_pt = (MV_FLAGS(cand) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(cand)]);
                        if (vic_pt < att_pt && !see_ge(b, cand, 0)) {
                            if (n_bad < 32) bad_caps[n_bad++] = cand;
                            continue;
                        }
                    }
                    m = cand;
                }
            } else if (stage == STG_KILLER0) {
                stage = STG_KILLER1;
                if (!skip_quiets && k0 != MV_NONE && k0 != tt_move &&
                    !MV_IS_TACTICAL(k0) && is_pseudo_legal(b, k0)) {
                    m = k0;
                }
            } else if (stage == STG_KILLER1) {
                stage = STG_COUNTERMOVE;
                if (!skip_quiets && k1 != MV_NONE && k1 != tt_move && k1 != k0 &&
                    !MV_IS_TACTICAL(k1) && is_pseudo_legal(b, k1)) {
                    m = k1;
                }
            } else if (stage == STG_COUNTERMOVE) {
                stage = STG_GEN_QUIET;
                if (!skip_quiets && cm != MV_NONE && cm != tt_move && cm != k0 && cm != k1 &&
                    !MV_IS_TACTICAL(cm) && is_pseudo_legal(b, cm)) {
                    m = cm;
                }
            } else if (stage == STG_GEN_QUIET) {
                int prune_quiets = 0;
                if (!skip_quiets && !pv_node && !in_chk && !mate_threat && legal > 0 &&
                    depth <= 4 && best_score > -SCORE_MATE_IN_MAX) {
                    int lmp_lim = improving ? (int)LMP_IMP[depth] : (int)LMP_NOIMP[depth];
                    if (n_quiets >= lmp_lim || static_eval + FUT_MARGIN[depth] <= alpha) {
                        prune_quiets = 1;
                    }
                }
                if (skip_quiets) {
                    stage = STG_BAD_TACT;
                } else if (prune_quiets) {
                    /* Fast path: skip movegen_quiet unless a threat-escape or 7th-rank pawn push may exist */
                    uint8_t us_c = b->side;
                    uint8_t rank6 = (us_c == WHITE) ? 0x50u : 0x20u;
                    int pi, has_r6 = 0;
                    for (pi = 0; pi < (int)b->pwcount[us_c]; pi++) {
                        if ((b->pwlist[us_c][pi] & 0x70u) == rank6) { has_r6 = 1; break; }
                    }
                    if (threat_sq == SQ_NONE && !has_r6) {
                        skip_quiets = 1;
                        stage = STG_BAD_TACT;
                    } else {
                        int ti, n_sp = 0;
                        cnt = movegen_quiet(b, moves);
                        for (ti = 0; ti < cnt; ti++) {
                            HMove qm = moves[ti];
                            uint8_t f88 = MV_FROM88(qm);
                            uint8_t t88 = MV_TO88(qm);
                            if ((threat_sq != SQ_NONE && f88 == threat_sq) ||
                                (has_r6 && PC_TYPE(b->sq[f88]) == PT_PAWN && ((t88 & 0x70u) == 0x60u || (t88 & 0x70u) == 0x10u))) {
                                moves[n_sp] = qm;
                                scores[n_sp++] = 10000;
                            }
                        }
                        cnt = n_sp;
                        q_spec_end = n_sp;
                        q_pos_end = n_sp;
                        q_neg_start = n_sp;
                        idx = 0;
                        stage = (cnt > 0) ? STG_QUIET : STG_BAD_TACT;
                    }
                } else {
                    uint8_t us = b->side;
                    q_spec_end = 0;
                    cnt = movegen_quiet(b, moves);
                    if (cnt > 0) {
                        uint8_t rank6 = (us == WHITE) ? 0x50u : 0x20u;
                        int pi, has_r6 = 0;
                        for (pi = 0; pi < (int)b->pwcount[us]; pi++) {
                            if ((b->pwlist[us][pi] & 0x70u) == rank6) { has_r6 = 1; break; }
                        }
                        if (threat_sq != SQ_NONE || has_r6) {
                            /* Pull special quiets (threat-escape & 7th-rank pushes) to [0..q_spec_end-1] BEFORE DNF partition! */
                            int ti;
                            for (ti = 0; ti < cnt; ti++) {
                                HMove qm = moves[ti];
                                uint8_t f88 = MV_FROM88(qm);
                                uint8_t t88 = MV_TO88(qm);
                                if ((threat_sq != SQ_NONE && f88 == threat_sq) ||
                                    (has_r6 && PC_TYPE(b->sq[f88]) == PT_PAWN && ((t88 & 0x70u) == 0x60u || (t88 & 0x70u) == 0x10u))) {
                                    moves[ti] = moves[q_spec_end];
                                    moves[q_spec_end] = qm;
                                    scores[q_spec_end++] = 10000;
                                }
                            }
                        }
                        if (cnt > q_spec_end) {
                            uint32_t part = score_quiets_part(moves + q_spec_end, scores + q_spec_end,
                                                              cnt - q_spec_end, &g_ctx.history[us][0][0]);
                            q_pos_end   = q_spec_end + (int)(part & 0xFFFFu);
                            q_neg_start = q_spec_end + (int)(part >> 16);
                        } else {
                            q_pos_end   = q_spec_end;
                            q_neg_start = q_spec_end;
                        }
                    } else {
                        q_pos_end = 0;
                        q_neg_start = 0;
                    }
                    idx = 0;
                    stage = STG_QUIET;
                }
            } else if (stage == STG_QUIET) {
                if (idx >= cnt || skip_quiets) {
                    stage = STG_BAD_TACT;
                } else {
                    HMove cand;
                    if (idx < q_pos_end) {
                        cand = pick_best_move(moves, scores, q_pos_end, idx);
                        m_hist = scores[idx++];
                    } else if (idx < q_neg_start) {
                        cand = moves[idx++];
                        m_hist = 0;
                    } else {
                        cand = pick_best_move(moves, scores, cnt, idx);
                        m_hist = scores[idx++];
                    }
                    have_hist = 1;
                    if (cand == tt_move || cand == k0 || cand == k1 || cand == cm) continue;
                    m = cand;
                }
            } else if (stage == STG_BAD_TACT) {
                if (bad_i >= n_bad) {
                    stage = STG_DONE;
                    break;
                }
                m = bad_caps[bad_i++];
                is_bad_cap = 1;
            } else {
                break;
            }
        }

        if (m == MV_NONE) break;

        {
            int is_tact = MV_IS_TACTICAL(m);
            uint8_t moved_pc = b->sq[MV_FROM88(m)];
            int is_special_quiet = (!is_tact) && (
                (threat_sq != SQ_NONE && MV_FROM88(m) == threat_sq) ||
                (PC_TYPE(moved_pc) == PT_PAWN && ((MV_TO88(m) & 0x70u) == 0x60u || (MV_TO88(m) & 0x70u) == 0x10u))
            );
            Score sc;

            /* Move-loop pruning (non-PV, not in check, no mate threat, after >= 1 legal move) */
            if (!pv_node && !in_chk && !mate_threat && legal > 0 && best_score > -SCORE_MATE_IN_MAX) {
                if (!is_tact) {
                    if (!is_special_quiet && depth <= 4) {
                        int lmp_lim = improving ? (int)LMP_IMP[depth] : (int)LMP_NOIMP[depth];
                        if (n_quiets >= lmp_lim) {
                            if (stage == STG_QUIET && idx > q_spec_end) skip_quiets = 1;
                            continue;
                        }
                        if (static_eval + FUT_MARGIN[depth] <= alpha) {
                            if (stage == STG_QUIET && idx > q_spec_end) skip_quiets = 1;
                            continue;
                        }
                        if (depth <= 3 && legal >= 4) {
                            int16_t hval = have_hist ? m_hist : g_ctx.history[b->side][MV_FROM64(m)][MV_TO64(m)];
                            if (hval < HIST_PRUNE_LIM[depth]) continue;
                        }
                        if (!see_ge(b, m, SEE_Q_MARGIN[depth])) {
                            continue;
                        }
                    }
                } else if (is_bad_cap && depth <= 4) {
                    if (!see_ge(b, m, SEE_C_MARGIN[depth])) continue;
                }
            }

            {
                uint8_t cap_vic = MV_IS_CAP(m) ? ((MV_FLAGS(m) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(m)])) : 0;
                uint32_t nodes_before = (ply == 0) ? node_count() : 0u;
                int mk = make_move_search(b, m, &u, in_chk);
                if (!mk) continue;
                legal++;
                g_ctx.move_stack[ply] = m;
                {
                    int child_chk = mk - 1;
                    if (legal == 1) {
                        sc = (Score)(-via_gate(b, (Score)(-beta), (Score)(-alpha), ply + 1, depth - 1, child_chk, 1));
                    } else {
                        int R = 0;
                        if (depth >= 3 && legal >= 3 && !is_tact && !in_chk && !is_special_quiet) {
                            int expected=-1;
                            int d_idx = (depth < 64) ? depth : 63;
                            int m_idx = (legal < 64) ? legal : 63;
                            R = (int)LMR_TBL[d_idx][m_idx];
                            if (pv_node) R--;
                            if (!improving) R++;
                            if (mate_threat) R--;
                            if (m == k0 || m == k1 || m == cm) R--;
                            /* History-modulated LMR (shift by 11 = /2048, zero division!) */
                            {
                                int16_t hval = have_hist ? m_hist : g_ctx.history[b->side ^ 1u][MV_FROM64(m)][MV_TO64(m)];
                                if (eligible) {
                                    int16_t c = lookup(g_ctx.reply,&row[MV_TO64(m)],prior,moved_pc,depth,hval,R-child_chk,&expected);
                                    R -= (int)(((int32_t)hval + 4L*c) >> 11);
                                } else R -= (int)(hval >> 11);
                            }
                            if (child_chk) R--;
                            if (R < 0) R = 0;
                            if (R > depth - 2) R = depth - 2;
                            if (eligible) assert(expected==R);
                        }

                        sc = (Score)(-via_gate(b, (Score)(-alpha - 1), (Score)(-alpha), ply + 1, depth - 1 - R, child_chk, 1));

                        if (R > 0 && sc > alpha && !g_ctx.stopped) {
                            sc = (Score)(-via_gate(b, (Score)(-alpha - 1), (Score)(-alpha), ply + 1, depth - 1, child_chk, 1));
                        }
                        if (sc > alpha && sc < beta && !g_ctx.stopped) {
                            sc = (Score)(-via_gate(b, (Score)(-beta), (Score)(-alpha), ply + 1, depth - 1, child_chk, 1));
                        }
                    }
                }

                unmake_move(b, &u);
                if (g_ctx.stopped) return 0;

                if (sc > best_score) {
                    best_score = sc;
                    best_move = m;
                    if (ply == 0) {
                        g_ctx.root_best = m;
                        g_ctx.root_score = sc;
                        g_ctx.root_best_nodes = node_count() - nodes_before;
                        if (sc > alpha) {
                            g_ctx.root_best_ok = m;
                            g_ctx.root_score_ok = sc;
                        }
                    }
                    if (sc > alpha) {
                        alpha = sc;
                        if (alpha >= beta) {
                            int16_t bonus = HIST_BONUS[depth < 16 ? depth : 15];
                            int q;
                            if (!is_tact) {
                                if (m != g_ctx.killers[ply][0]) {
                                    g_ctx.killers[ply][1] = g_ctx.killers[ply][0];
                                    g_ctx.killers[ply][0] = m;
                                }
                                if (ply > 0 && g_ctx.move_stack[ply - 1] != MV_NONE) {
                                    HMove pm = g_ctx.move_stack[ply - 1];
                                    g_ctx.countermove[b->side ^ 1u][MV_FROM64(pm)][MV_TO64(pm)] = m;
                                }
                                update_history(&g_ctx.history[b->side][MV_FROM64(m)][MV_TO64(m)], bonus);
                                if (row) update_both(g_ctx.reply,&row[MV_TO64(m)], prior, b->sq[MV_FROM88(m)], bonus);
                                for (q = 0; q < n_quiets; q++) {
                                    HMove qm = quiets_tried[q];
                                    update_history(&g_ctx.history[b->side][MV_FROM64(qm)][MV_TO64(qm)], (int16_t)(-bonus));
                                    if (row) update_both(g_ctx.reply,&row[MV_TO64(qm)], prior, b->sq[MV_FROM88(qm)], (int16_t)(-bonus));
                                }
                            } else if (cap_vic >= PT_PAWN && cap_vic <= PT_KING) {
                                update_history(&g_ctx.cap_hist[moved_pc][MV_TO64(m)][cap_vic], bonus);
                            }
                            for (q = 0; q < n_tacts; q++) {
                                update_history(&g_ctx.cap_hist[tacts_att[q]][MV_TO64(tacts_tried[q])][tacts_vic[q]], (int16_t)(-bonus));
                            }
                            break;
                        }
                    }
                }

                if (!is_tact) {
                    if (n_quiets < 64) quiets_tried[n_quiets++] = m;
                } else if (cap_vic >= PT_PAWN && cap_vic <= PT_KING && n_tacts < 32) {
                    tacts_tried[n_tacts] = m;
                    tacts_att[n_tacts] = moved_pc;
                    tacts_vic[n_tacts] = cap_vic;
                    n_tacts++;
                }
            }
        }
    }

    if (legal == 0) {
        return in_chk ? (Score)(-SCORE_MATE + ply) : 0;
    }

    {
        uint8_t flag;
        if (best_score <= orig_alpha) flag = TT_UPPER;
        else if (best_score >= beta)  flag = TT_LOWER;
        else                          flag = TT_EXACT;
        save_bound(b, best_move, best_score, depth, flag, ply);
    }
    g_ctx.child_best[ply] = best_move;

    return best_score;
}

void search_go(Board *b, const SearchLimits *lim, SearchResult *res)
{
    int d, max_d;
    HMove legal_moves[MAX_MOVES];
    int n_legal;
    Score prev_score = 0;
    HMove prev_best = MV_NONE;
    int stable_iters = 0;

    init_lmr_table();
    memset(res, 0, sizeof(*res));

    /* Instant GM Opening Book probe when enabled */
    if (lim->use_book) {
        HMove bm = book_probe(b);
        if (bm != MV_NONE) {
            res->best_move = bm;
            res->score = 0;
            res->depth = 0;
            res->nodes = 0;
            res->from_book = 1;
            return;
        }
    }
    g_ctx.lim = *lim;
    g_ctx.nodes = 0;
#ifdef __m68k__
    pulse_phase = 64;
#endif
    g_ctx.stopped = 0;
    g_ctx.root_best = MV_NONE;
    g_ctx.root_score = 0;
    g_ctx.start_ticks = lim->ticks_fn ? lim->ticks_fn() : 0;

    tt_new_age();

    {
        int c, f, t;
        for (c = 0; c < 2; c++)
            for (f = 0; f < 64; f++)
                for (t = 0; t < 64; t++)
                    g_ctx.history[c][f][t] >>= 2;
        rc_age(g_ctx.reply);
        memset(shadow_tag,0,sizeof shadow_tag);
    }
    memset(g_ctx.killers, 0, sizeof(g_ctx.killers));

    n_legal = movegen_legal(b, legal_moves);
    if (n_legal == 0) {
        res->best_move = MV_NONE;
        res->score = in_check(b, b->side) ? (Score)(-SCORE_MATE) : 0;
        return;
    }
    res->best_move = legal_moves[0];
    if (n_legal == 1 && lim->max_depth == 0) {
        res->score = eval_position(b);
        res->depth = 1;
        res->nodes = 1;
        return;
    }

    max_d = (lim->max_depth > 0 && lim->max_depth < MAX_PLY) ? lim->max_depth : (MAX_PLY - 1);

    /* Activate lazy 68K-NNUE accumulator stack at root ply 0 */
    b->acc = &g_nnue_acc[0];
    nnue_refresh_slot(b, b->acc);

    for (d = 1; d <= max_d; d++) {
        Score alpha = -SCORE_INF;
        Score beta  =  SCORE_INF;
        Score delta = 25;
        Score sc;
        uint32_t elapsed;
        uint32_t soft_lim = lim->soft_ticks;
        int failed_low = 0;
        g_ctx.root_depth = d;
        g_ctx.root_best_ok = MV_NONE;
        g_ctx.root_score_ok = -SCORE_INF;
        g_ctx.root_best_nodes = 0;
        {
        uint32_t iter_nodes_start = node_count();

        if (d >= 4 && prev_score > -SCORE_MATE_IN_MAX && prev_score < SCORE_MATE_IN_MAX) {
            alpha = (Score)(prev_score - delta);
            beta  = (Score)(prev_score + delta);
        }

        {
            int root_chk = in_check(b, b->side);
            for (;;) {
                sc = via_gate(b, alpha, beta, 0, d, root_chk, 1);
                if (g_ctx.stopped) break;

                if (sc <= alpha) {
                    failed_low = 1;
                    alpha = (Score)(alpha - delta);
                    if (alpha < -SCORE_INF) alpha = -SCORE_INF;
                    delta = (Score)(delta * 2 + delta / 2);
                    if (delta > 1000) alpha = -SCORE_INF;
                } else if (sc >= beta) {
                    beta = (Score)(beta + delta);
                    if (beta > SCORE_INF) beta = SCORE_INF;
                    delta = (Score)(delta * 2 + delta / 2);
                    if (delta > 1000) beta = SCORE_INF;
                } else {
                    break;
                }
            }
        }

        elapsed = lim->ticks_fn ? (lim->ticks_fn() - g_ctx.start_ticks) : 0;

        if (g_ctx.stopped && d > 1) {
            /* Salvage partial iteration if a new root move completed and beat prev_score */
            if (g_ctx.root_best_ok != MV_NONE && g_ctx.root_best_ok != res->best_move &&
                g_ctx.root_score_ok >= prev_score) {
                res->best_move = g_ctx.root_best_ok;
                res->score = g_ctx.root_score_ok;
            }
            break;
        }

        if (g_ctx.root_best != MV_NONE) {
            Score tm_prev = prev_score;
            int score_drop = (d >= 3 && sc + 25 < prev_score);
            if (g_ctx.root_best == prev_best && !score_drop && !failed_low) {
                stable_iters++;
            } else {
                stable_iters = 0;
            }
            prev_best = g_ctx.root_best;
            res->best_move = g_ctx.root_best;
            res->score = sc;
            res->depth = d;
            prev_score = sc;

            /* Dynamic soft time limit: fail-low / stability / root best-move node dominance + score trend! */
            if (soft_lim > 0 && d >= 4) {
                uint32_t iter_nodes = node_count() - iter_nodes_start;
                if (failed_low || score_drop) {
                    soft_lim = (soft_lim * 173u) >> 7; /* +35% on fail-low / score drop */
                    if (lim->hard_ticks && soft_lim > lim->hard_ticks) soft_lim = lim->hard_ticks;
                } else if (d >= 5 && iter_nodes > 256u && g_ctx.root_best_nodes * 4u >= iter_nodes * 3u && stable_iters >= 2) {
                    soft_lim = (soft_lim * 82u) >> 7;  /* -36% easy/dominant bestmove */
                } else if (stable_iters >= 3) {
                    soft_lim = (soft_lim * 96u) >> 7;  /* -25% stable bestmove */
                } else if (d >= 5 && iter_nodes > 256u && g_ctx.root_best_nodes * 5u < iter_nodes * 2u) {
                    soft_lim = (soft_lim * 154u) >> 7; /* +20% contested root moves */
                    if (lim->hard_ticks && soft_lim > lim->hard_ticks) soft_lim = lim->hard_ticks;
                }
                /* Score-trend multiplier (Obsidian/Alexandria, 32-bit shift math, 0 extra search cycles) */
                if (sc < SCORE_MATE_IN_MAX && sc > -SCORE_MATE_IN_MAX) {
                    int32_t lastm = (g_ctx.last_move_score != SCORE_NONE) ? (int32_t)g_ctx.last_move_score : (int32_t)sc;
                    int32_t f = 110 + ((((int32_t)tm_prev - sc) * 41) >> 5) + (((lastm - sc) * 51) >> 4);
                    if (f < 104) f = 104;
                    else if (f > 192) f = 192;
                    soft_lim = (soft_lim * (uint32_t)f) >> 7;
                    if (lim->hard_ticks && soft_lim > lim->hard_ticks) soft_lim = lim->hard_ticks;
                }
            }
        }

        if (lim->info_fn) {
            lim->info_fn(d, res->score, node_count(), elapsed, res->best_move);
        }

        if (g_ctx.stopped) break;
        if (sc > SCORE_MATE_IN_MAX || sc < -SCORE_MATE_IN_MAX) break;
        /* Predictive stop: ~2.2x branching per ply -> stop past ~72% soft to avoid wasting hard limit */
        if (soft_lim) {
            uint32_t cutoff = (d >= 3 && !failed_low) ? ((soft_lim * 92u) >> 7) : soft_lim;
            if (elapsed >= cutoff) break;
        }
        }
    }

    b->acc = NULL;
    g_ctx.last_move_score = (res->score < SCORE_MATE_IN_MAX && res->score > -SCORE_MATE_IN_MAX) ? res->score : SCORE_NONE;

    res->nodes = node_count();
    res->elapsed_ticks = lim->ticks_fn ? (lim->ticks_fn() - g_ctx.start_ticks) : 0;
    res->stopped = g_ctx.stopped;

    if (res->best_move != MV_NONE) {
        Undo u;
        if (make_move(b, res->best_move, &u)) {
            TTEntry *tte = tt_probe(b->hash, b->hash_hi);
            if (tte && tte->move != MV_NONE) {
                res->ponder_move = tte->move;
            }
            unmake_move(b, &u);
        }
    }
}

/* This driver runs one leg per process. Restore the board (including
 * piece-list order), both caches, age, histories, stack and search context. */
static struct {
    Board b;
    SearchCtx ctx;
    TTBucket table[BYTES/16];
    EvalEntry eval[EVAL_TT_SIZE];
    NnueAcc acc[MAX_PLY+4];
    uint8_t age;
} warm;
static Board live;

static void snapshot(void)
{
    warm.b=live; warm.ctx=g_ctx; warm.age=g_age;
    memcpy(warm.table,g_tt,BYTES);
    memcpy(warm.eval,g_eval_tt,sizeof g_eval_tt);
    memcpy(warm.acc,g_nnue_acc,sizeof g_nnue_acc);
}

static void restore(void)
{
    live=warm.b; g_ctx=warm.ctx; g_age=warm.age;
    memcpy(g_tt,warm.table,BYTES);
    memcpy(g_eval_tt,warm.eval,sizeof g_eval_tt);
    memcpy(g_nnue_acc,warm.acc,sizeof g_nnue_acc);
}

static void iteration(int d,Score s,uint32_t n,uint32_t ticks,HMove m)
{
    (void)ticks;
    printf("@ %d %d %u %u\n",d,s,n,m);
}

static int play(unsigned limit,int target)
{
    restore();
    queries=less=more=0;
    SearchLimits lim={.max_nodes=limit,.max_depth=target,.info_fn=iteration};
    SearchResult r;
    search_go(&live,&lim,&r);
    char u[8];
    move_to_str(r.best_move,u);
    Undo undo;
    assert(r.best_move && make_move(&live,r.best_move,&undo));
    unmake_move(&live,&undo);
    printf("%d %d %s %d %d %u %d %d %d\n",arm,target,u,r.score,r.depth,r.nodes,queries,less,more);
    return r.depth;
}

static void probe(void)
{
    snapshot();
    int target=0;
    for (arm=0;arm<ARMS;arm++) {
        int level=play(arm==1 ? 90112 : arm==2 ? 106496 : 98304,0);
        if (!arm) target=level;
        if (level<target) play(393216,target);
    }
    restore();
    arm=0;
}

int main(void)
{
    char line[128];
    board_init_tables();
    assert(tt_init(BYTES));
    search_clear_state();
    while (fgets(line,sizeof line,stdin)) {
        if (line[0]=='!') board_set_startpos(&live);
        else if (line[0]=='+') {
            HMove m=move_from_str(&live,line+1);
            Undo u;
            assert(m && make_move(&live,m,&u));
        } else if (line[0]=='*') probe();
        else {
            SearchLimits lim={0};
            SearchResult r;
            int s,d;
            unsigned n;
            char want[8],got[8];
            assert(sscanf(line,"? %u%d%7s%d%d%u",&lim.max_nodes,&lim.max_depth,want,&s,&d,&n)==6);
            search_go(&live,&lim,&r);
            move_to_str(r.best_move,got);
            assert(!strcmp(want,got) && r.score==s && r.depth==d && r.nodes==n);
        }
    }
    tt_free();
    return ferror(stdout);
}
