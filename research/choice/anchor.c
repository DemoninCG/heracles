/* Independent cold readings for a common reference, in both directions. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "policy.h"
#include "nnue.h"
#include "eval.c"
#include "../revisit/contact.h"

extern void open_teacher(const char *);
extern int teacher_raw(const char *);
static int16_t risk[RISK],guard[GUARD];

static void load(const char *path,void *data,size_t length) {
    FILE *f=fopen(path,"rb");
    if (!f || fread(data,1,length,f)!=length || fgetc(f)!=EOF || fclose(f)) abort();
}

static void report(const Board *b) {
    char fen[192];
    board_to_fen(b,fen,sizeof fen);
    size_t n=strlen(fen)-3;
    assert(!strcmp(fen+n,"0 1"));
    snprintf(fen+n,sizeof fen-n,"%u %u",(unsigned)b->halfmove,b->ply/2u+1);
    int s=clamp(teacher_raw(fen)*2/7,-20000,20000);
    int h=nnue_eval_board(b);
    Terms t;
    graph(&t,b->sq,b->side,b->phase,GUARD);
    int r=h+apply_terms(&t,b->phase,h,material(b),risk,RISK);
    int g=h+apply_terms(&t,b->phase,h,material(b),guard,GUARD);
    printf("[%d,%d,%d,%d]",h,s,r,g);
}

int main(int argc,char **argv) {
    if (argc!=4) return 2;
    board_init_tables();
    init_graph();
    open_teacher(argv[1]);
    load(argv[2],risk,sizeof risk);
    load(argv[3],guard,sizeof guard);
    char line[8192];
    while (fgets(line,sizeof line,stdin)) {
        Board b;
        board_set_startpos(&b);
        for (char *m=strtok(line," \r\n");m;m=strtok(NULL," \r\n")) {
            HMove move=move_from_str(&b,m);
            Undo u;
            if (!move || !make_move(&b,move,&u)) abort();
        }
        assert(!b.acc && !in_check(&b,b.side^1));
        if (in_check(&b,b.side)) {
            puts("null");
            continue;
        }
        printf("[");
        report(&b);
        printf(",");
        b.side^=1;
        b.ep_sq=SQ_NONE;
        report(&b);
        puts("]");
    }
    return ferror(stdin)||ferror(stdout);
}
