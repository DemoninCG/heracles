/* Independent interpreter for the closed P21 instruction set. Input is
 * big-endian machine code, not the instructions or labels of the emitter.
 * Only the three square reads, read of a pawn and sequential stores are
 * admitted. Include branch direction, DBRA expiry and variable LSL price. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "cycle_table.h"

typedef struct {
    uint16_t d[8];
    int ip;
} State;

static uint16_t code[300];
static int end, counts[300], clocks[300];
static const int pieces[] = {0,1,2,3,4,5,6,9,10,11,12,13,14};

static State enter(int side, int ep)
{
    return (State){{0x5a5a,0xb00b,0xffff,ep,side,8*(1-side),0x7fff,0},0};
}

static int step(State *state, int x, int left, int front, int right, int last, int weight)
{
    uint16_t *d=state->d;
    int side=d[4], ep=d[3], ip=state->ip;
    int sq[3]={left,front,right};
    int to=x+(side ? -16 : 16);
    int promo=side ? x < 32 : x >= 96;
    int needed[3]={promo ? 1 : 0, promo ? 0 : 2, 2};
    int got=0, read=0, pawns=0, tails=0, n=0;
    uint8_t output[6];
    int a=0,b=0,valid=0;
    d[7]=last ? 0 : 1;
    for (int iter=0; ip!=end; ++iter) {
        assert(iter < 100 && ip>=0 && ip<end);
        int pc=ip, op=code[ip++], k=(op>>9)&7, src=op&7;
        int price=CM_BASE[op], fam=CM_FAM[op];
        assert(price && (fam==0 || fam==2 || fam==3 || op==0xe149));
        if ((op & 0xf000)==0x6000) {
            int take=0, next=ip;
            int disp=(int8_t)op;
            if (!disp) disp=(int16_t)code[ip++];
            assert(!(disp&1) && (valid || (op>>8)==0x60));
            switch(op>>8) {
            case 0x60: take=1; break;
            case 0x64: take=a>=b; break;
            case 0x65: take=a<b; break;
            case 0x66: take=a!=b; break;
            case 0x67: take=a==b; break;
            case 0x6a: take=(int8_t)(a-b)>=0; break;
            case 0x6b: take=(int8_t)(a-b)<0; break;
            case 0x6e: take=(int8_t)a>(int8_t)b; break;
            case 0x6f: take=(int8_t)a<=(int8_t)b; break;
            default: abort();
            }
            if (take) ip=next+disp/2;
            else price=CM_ALT[op];
        } else if (op==0x51cf) {
            int disp=(int16_t)code[ip];
            ++tails;
            assert(!(disp&1) && tails==1);
            if (--d[7]==65535) { price+=4; ++ip; }
            else ip+=disp/2;
        } else {
            valid=0;
            if ((op & 0xf100)==0x7000) {
                assert(k==0 || k==1 || k==2 || k==6);
                d[k]=(int8_t)op;
            } else if (op==0x1231 || op==0x4a31 || op==0x0131 || op==0x0531) {
                int ext=code[ip++], reg=ext>>12;
                assert((reg==2 || reg==6) && !(ext&0x0f00));
                int i=(int16_t)d[reg]+(int8_t)ext-to+1;
                assert(read<2+promo && i==needed[read]);
                ++read;
                a=sq[i]; b=0; valid=1;
                if (op==0x1231) d[1]=(d[1]&0xff00)|a;
                else if (op!=0x4a31) a&=1<<(d[k]&7);
            } else if ((op&0xf1f8)==0xb000) {
                a=(uint8_t)d[k]; b=(uint8_t)d[src]; valid=1;
            } else if ((op&0xfff8)==0x0c00) {
                a=(uint8_t)d[src]; b=code[ip++]; valid=1;
            } else switch (op) {
            case 0x4a44: a=d[4]; b=0; valid=1; break;
            case 0x4a03: a=d[3]; b=0; valid=1; break;
            case 0xb443: a=d[2]; b=d[3]; valid=1; break;
            case 0x1c1a: d[6]=(d[6]&0xff00)|x; ++pawns; break;
            case 0x3406: d[2]=d[6]; break;
            case 0x3202: d[1]=d[2]; break;
            case 0x3400: d[2]=d[0]; break;
            case 0x0642: d[2]+=code[ip++]; break;
            case 0x0442: d[2]-=code[ip++]; break;
            case 0x5442: d[2]+=2; break;
            case 0x5342: --d[2]; break;
            case 0x5502: d[2]=(d[2]&0xff00)|(uint8_t)(d[2]-2); break;
            case 0xd003: d[0]=(d[0]&0xff00)|(uint8_t)(d[0]+d[3]); break;
            case 0xd206: d[1]=(d[1]&0xff00)|(uint8_t)(d[1]+d[6]); break;
            case 0xe149: d[1]<<=8; price+=16; break;
            case 0x0201: d[1]&=0xff00|code[ip++]; break;
            case 0x8246: d[1]|=d[6]; break;
            case 0x0041: d[1]|=code[ip++]; break;
            case 0x30c1:
                assert(got<=4 && !(got&1));
                output[got++]=d[1]>>8;
                output[got++]=d[1];
                break;
            case 0x10c1: case 0x10c6:
                assert(got<6);
                output[got++]=d[src];
                break;
            default: fprintf(stderr,"bad opcode %04x at %d\n",op,pc*2); abort();
            }
        }
        assert(ip>=0 && ip<=end && price>0);
        if (weight) { counts[pc]+=weight; clocks[pc]+=weight*price; }
        if (tails && !last) break;
    }
    assert(pawns==1 && tails==1 && read==2+promo && last==(ip==end));
    assert(d[3]==ep && d[4]==side && d[5]==8*(1-side) && d[7]==(last ? 65535 : 0));
    state->ip=ip;
    int expected[3];
    if (promo && !front) expected[n++]=0x0888|(to<<8)|x;
    for (int j=0;j<=2;j+=2) {
        int y=to+j-1,v=sq[j];
        if (v>0 && v<128 && (v&8)==8*(1-side))
            expected[n++]=(promo ? 0x8888 : 0x8000)|(y<<8)|x;
        if (!promo && !v && y==ep) expected[n++]=0x8008|(y<<8)|x;
    }
    if (got!=2*n) return 0;
    for (int i=0;i<n;++i)
        if (256*output[2*i]+output[2*i+1]!=expected[i]) return 0;
    return 1;
}

static State context(int side, int ep, int prev)
{
    State s=enter(side,ep);
    if (prev!=2) {
        int x=prev ? (side ? 17 : 97) : 49;
        assert(step(&s,x,9,0,1,0,0));
    }
    return s;
}

/* Enumerate every one-pawn input on the actual board alphabet. Feed the
 * next iteration from ordinary and promotion backedges as well as entry.
 * Check the invariant projection at the next taken DBRA: no test may
 * consume old flags; D1 is written before use, D6.b is a fresh pawn,
 * D2 is killed unconditionally in the old and byte-only loops. */
static long long verify(int legacy)
{
    long long cases=0;
    for (int side=0;side<=1;++side) for (int ep=0;ep<=128;++ep) {
        if (ep<128 && (ep&0x88)) continue;
        State in[3];
        for (int j=0;j<3;++j) in[j]=context(side,ep,j);
        for (int x=0;x<120;++x) {
            if (x&0x88) continue;
            int to=x+(side ? -16 : 16), promo=side ? x<32 : x>=96;
            int l=(to-1)&0x88, r=(to+1)&0x88, f=to&0x88;
            for (int i=0;i<(l ? 1 : 13);++i)
            for (int j=0;j<(!promo || f ? 1 : 13);++j)
            for (int k=0;k<(r ? 1 : 13);++k)
            for (int prev=0;prev<3;++prev)
            for (int last=0;last<=1;++last) {
                State s=in[prev];
                assert(step(&s,x,l?128:pieces[i],f?128:pieces[j],r?128:pieces[k],last,0));
                if (!last) {
                    State next=in[promo];
                    assert(s.ip==next.ip && s.d[0]==next.d[0]);
                    assert(legacy || s.d[2]==next.d[2]);
                    assert((s.d[6]>>8)==(next.d[6]>>8));
                }
                ++cases;
            }
        }
    }
    return cases;
}

int main(int argc, char **argv)
{
    assert(argc==3);
    FILE *bin=fopen(argv[1],"rb");
    assert(bin);
    int hi,lo;
    while ((hi=fgetc(bin))!=EOF) {
        lo=fgetc(bin);
        assert(lo>=0 && end<300);
        code[end++]=(hi<<8)|lo;
    }
    fclose(bin);
    int proof=atoi(argv[2]);
    if (proof<0) {
        for (int side=0;side<=1;++side) {
            int x=side?67:51, ep=x+(side?-17:15);
            State s=enter(side,ep);
            printf("%d %d %d %d\n",side,x,ep,step(&s,x,0,0,0,1,0));
        }
        return 0;
    }
    printf("%lld\n",proof ? verify(proof==1) : 0);
    int n;
    while (scanf("%d",&n)==1) {
        memset(clocks,0,sizeof clocks);
        memset(counts,0,sizeof counts);
        for (int j=0;j<n;++j) {
            int side,ep,x,l,f,r,prev,last,w;
            assert(scanf("%d%d%d%d%d%d%d%d%d",&side,&ep,&x,&l,&f,&r,&prev,&last,&w)==9);
            State s=context(side,ep,prev);
            assert(step(&s,x,l,f,r,last,w));
        }
        for (int i=0;i<end;++i)
            if (counts[i]) printf("%d %d %d %d\n",2*i,code[i],counts[i],clocks[i]);
        puts("END");
    }
}
