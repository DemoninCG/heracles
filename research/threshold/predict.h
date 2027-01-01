/* The entire deployable classifier API. Tables threshold the gap H-beta;
 * trees compare integer features and return a bit. */
#ifndef H_THRESHOLD_PREDICT
#define H_THRESHOLD_PREDICT
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
typedef struct {
    int kind,words;
    int16_t code[14336];
} BitModel;

static int get_word(FILE *file) {
    int a=fgetc(file),b=fgetc(file);
    if (a==EOF || b==EOF) abort();
    return (int16_t)(a+256*b);
}

static void load_bits(BitModel *t,const char *name) {
    FILE *file=fopen(name,"rb");
    if (!file) {perror(name);exit(2);}
    t->kind=get_word(file);
    t->words=get_word(file);
    if (t->kind<0 || t->kind>3 || t->words<1 || t->words>14336) abort();
    if ((t->kind==0 && t->words!=1) || (t->kind==1 && t->words!=1024) ||
        (t->kind==2 && t->words!=14336) || (t->kind==3 && t->words%4)) abort();
    for (int j=0;j<t->words;j++) t->code[j]=(int16_t)get_word(file);
    if (fgetc(file)!=EOF || ferror(file) || fclose(file)) abort();
    if (t->kind==3) for (int j=0;j<t->words;j+=4) {
        int k=t->code[j];
        if (k<0) {
            if (t->code[j+1]!=1 && t->code[j+1]!=0) abort();
        } else {
            if (k>=14) abort();
            for (int i=j+2;i<=j+3;i++)
                if (t->code[i]<=j/4 || t->code[i]>=t->words/4) abort();
        }
    }
}

static int bit_bin(int x) {
    return x < -512?0:x>=512?15:8+(x>>6);
}

static int predict(const BitModel *t,const uint8_t *board,int side,unsigned previous,
                   int h,int beta,int phase,int material) {
    int gap=h-beta;
    if (t->kind==0) return gap>=t->code[0];
    int group=(phase>=10)+(phase>=13)+(phase>=19);
    int row=256*group+16*bit_bin(h)+bit_bin(material-h);
    if (t->kind==1) return gap>=t->code[row];
    int to=(previous>>8)&119,from=previous&119;
    int piece=previous?(board[to]&7):0,cap=(previous>>15)&1;
    if (t->kind==2) return gap>=t->code[row+1024*(piece+7*cap)];
    int r=to>>4, f=to&7, delta=r-(from>>4), df=f-(from&7);
    int flip=7*(1-side), pawn=1+8*side, under=0;
    if (previous) {
        int x=to+(side ? 16 : -16);
        under=((!((x-1)&0x88) && board[x-1]==pawn) || (!((x+1)&0x88) && board[x+1]==pawn));
    }
    int values[14]={h,beta,material,gap,material-h,material-beta,phase,cap,piece,
                    previous?((from>>4)^flip):-1,previous?(r^flip):-1,
                    previous?(f<=3?f:7-f):-1,abs(delta)>abs(df)?abs(delta):abs(df),under};
    const int16_t *p=t->code;
    while (p[0]>=0) p=t->code+4*p[values[p[0]]<=p[1]?2:3];
    return p[1];
}
#endif
