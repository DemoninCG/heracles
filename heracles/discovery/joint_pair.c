/* D32. Interpret only the new linked pair instructions. Table reads
 * carry symbolic addresses, with the two proven zero words elided.
 * No caller state other than A0, A1, D0, A3 and CCR is writable. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int bin(int x)
{
    return (x>=0)+(x>0)+(x>127);
}

static int execute(const unsigned *code, int n, int l, int h)
{
    uint32_t d = (uint32_t)(4*h)*65536u + (uint32_t)(4*l);
    /* First instruction MOVE.L (A0)+,D0. */
    int pc=1, cycles=12, N=d>>31, Z=!d, C=0, V=0;
    int lo=4*(l>127 ? 127 : l);
    int hi=4*(h>127 ? 127 : h)+2;
    for (;;) {
        assert(pc>0 && pc<n && cycles<200);
        unsigned op=code[pc++];
        int off,take;
        switch(op) {
        case 0x4a40: /* TST.W D0 */
            N=(d>>15)&1; Z=!(uint16_t)d; C=V=0; cycles+=4; break;
        case 0xb043: { /* CMP.W D3,D0; D3.W == 508 */
            uint16_t src=d, diff=src-508;
            N=diff>>15; Z=!diff; C=src<508; V=(src>>15) && !N;
            cycles+=4; break;
        }
        case 0x4840: /* SWAP D0 */
            d=(d<<16)|(d>>16); N=d>>31; Z=!d; C=V=0; cycles+=4; break;
        case 0xd6f1: /* ADDA.W d8(A1,D0.W),A3 */
            assert(pc<n && (code[pc]==0 || code[pc]==2 || code[pc]==3));
            off=(int16_t)d+(int)code[pc++]; cycles+=18;
            goto read_word;
        case 0xd6e9: /* ADDA.W d16(A1),A3 */
            assert(pc<n && (code[pc]==508 || code[pc]==510));
            off=code[pc++]; cycles+=16;
        read_word:
            assert(off>=0 && off<=510 && !(off&1));
            if (off>2) {
                if (off&2) { assert(off==hi); hi=0; }
                else       { assert(off==lo); lo=0; }
            }
            break;
        case 0xd2c4: /* ADDA.W D4,A1; D4.W == 512 */
            assert(pc==n && lo<=0 && hi<=2);
            return cycles+8;
        default:
            assert((op&255) && !(op&1));
            switch (op>>8) {
            case 0x60: take=1; break;              /* BRA */
            case 0x62: take=!C && !Z; break;       /* BHI */
            case 0x63: take=C || Z; break;         /* BLS */
            case 0x6a: take=!N; break;             /* BPL */
            case 0x6b: take=N; break;              /* BMI */
            case 0x6e: take=!Z && N==V; break;     /* BGT */
            case 0x6f: take=Z || N!=V; break;      /* BLE */
            default: assert(0);
            }
            if (take) pc+=(int8_t)op/2;
            cycles+=take ? 10 : 8;
        }
    }
}

int main(int argc, char **argv)
{
    unsigned code[60];
    int price[16];
    assert(argc==18);
    int n=strlen(argv[1])/4;
    assert(n>=2 && n<=60 && strlen(argv[1])==(size_t)n*4);
    for (int i=0;i<n;i++) assert(sscanf(argv[1]+4*i,"%4x",code+i)==1);
    assert(code[0]==0x2018 && code[n-1]==0xd2c4);
    for (int i=0;i<16;i++) price[i]=atoi(argv[i+2]);
    unsigned count=0;
    for (int l=-8191;l<=8191;l++)
        for (int h=-8191;h<=8191;h++) {
            int cycles=execute(code,n,l,h);
            assert(cycles==price[4*bin(l)+bin(h)]);
            ++count;
        }
    printf("%u\n",count);
    return 0;
}
