/* Test the exact host function on all binary examples from Python. */
#include "predict.h"
typedef struct { int16_t x[20]; uint8_t pc[64]; } Quiz;
void verify(const char *name,const Quiz *q,int n,uint8_t *out) {
    BitModel model;
    load_bits(&model,name);
    for (int i=0;i<n;i++) {
        const int16_t *x=q[i].x;
        uint8_t board[128]={0};
        for (int j=0;j<64;j++) board[(j&7)+2*(j&56)]=q[i].pc[j];
        out[i]=(uint8_t)predict(&model,board,x[5],(uint16_t)x[11],x[7],x[6],x[4],x[10]);
    }
}
