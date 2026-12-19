/* Exhaustive linked-pair check for D03 and D05/06. Interpret a deliberately tiny
 * whitelist; each indexed ADDA.W emits a symbolic signed-word read. Matching
 * the ordered addresses proves the sum for arbitrary table words and bias.
 * D0 and flags are dead at the join (DBRA ignores CCR; next MOVE sets it).
 * All other registers except A0/A1/A3 are read-only in this instruction set. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

static int execute(const unsigned *code, int words, int stride, int l, int h,
                   const int *expected, int count)
{
    int center = stride == 514 ? 256 : 0;
    int cap = center ? 256 : stride-4;
    uint32_t packed = center ? (uint32_t)(2*h) * 65536u - (uint32_t)(2*l)
                             : (uint32_t)(4*h) * 65536u + (uint32_t)(4*l);
    uint32_t d0 = 0;
    int next = 0, clocks = 0, a0 = 0, a1 = 0, reads = 0, cmp = 0;
    while (next < words) {
        assert(next >= 0 && clocks < 200);
        unsigned op = code[next++];
        int off, take;
        switch (op) {
        case 0x2018: /* MOVE.L (A0)+,D0 */
            assert(a0 == 0);
            a0 += 4; d0 = packed; cmp = (int32_t)d0; clocks += 12; break;
        case 0x4a40: cmp = (int16_t)d0; clocks += 4; break; /* TST.W */
        case 0xb043: cmp = (int16_t)d0-cap; clocks += 4; break; /* CMP.W D3,D0 */
        case 0x3003: d0 = (d0 & 0xffff0000u) | cap; cmp = cap; clocks += 4; break;
        case 0xb045: assert(center); cmp = (int16_t)d0+256; clocks += 4; break;
        case 0x3005:
            assert(center);
            d0 = (d0 & 0xffff0000u) | 0xff00; cmp = -256; clocks += 4; break;
        case 0x4840: d0 = (d0 << 16) | (d0 >> 16); cmp = (int32_t)d0; clocks += 4; break;
        case 0x5240:
            /* ADDQ.W #1,D0. No overflow along these borrow paths. */
            assert((int16_t)d0 != 32767);
            d0 = (d0 & 0xffff0000u) | ((d0+1) & 65535);
            cmp = (int16_t)d0; clocks += 4; break;
        case 0xd6f1: /* ADDA.W d8(A1,D0.W),A3 */
            assert(next < words && code[next] < 256);
            off = center+a1+(int16_t)d0+(int8_t)code[next++];
            assert(!(off & 1) && off >= 0 && off <= stride-2);
            assert(reads < count && off == expected[reads]);
            ++reads; clocks += 18; break;
        case 0xd2c4: a1 += stride; clocks += 8; break;
        default:
            assert((op & 255) && !(op & 1));
            switch (op >> 8) {
            case 0x60: take = 1; break;        /* BRA */
            case 0x6a: take = cmp >= 0; break; /* BPL after MOVE.L */
            case 0x6b: take = cmp < 0; break;  /* BMI after MOVE/TST */
            case 0x6c: take = cmp >= 0; break; /* BGE after CMP */
            case 0x6f: take = cmp <= 0; break; /* BLE after TST/CMP */
            default: assert(0);
            }
            if (take) next += (int8_t)op/2;
            clocks += take ? 10 : 8;
        }
    }
    assert(next == words && reads == count && a0 == 4 && a1 == stride);
    return clocks;
}

int main(int argc, char **argv)
{
    unsigned code[2][32];
    const int clocks[2][4] = {{44,74,92,128}, {42,82,84,120}};
    assert(argc == 3 && *argv[1]);
    int stride = !strcmp(argv[1],"opposed") ? 514 : !strcmp(argv[1],"interleaved") ? 516 : 512;
    int copies = stride == 512 ? 2 : 1;
    int words = strlen(argv[2])/4;
    assert(words == 27 || (stride != 512 && words == 32));
    for (int i=0; i<copies; ++i) {
        const char *src = argv[3-copies+i];
        assert(strlen(src) == (size_t)(4*words));
        for (int j=0; j<words; ++j)
            assert(sscanf(src+4*j, "%4x", &code[i][j]) == 1);
    }
    unsigned tested = 0;
    int opposed = stride == 514;
    int bound = opposed ? 9211 : 8191, cap = stride == 512 ? 127 : 128;
    for (int l=-bound; l<=bound; ++l) {
        for (int h=-bound; h<=bound; ++h) {
            /* Positive lanes must be read. Retain the existing zero-load
             * policy and check T[0]=0 separately via the integer oracle. */
            int high = h > 0 || (h == 0 && (opposed ? l <= 0 : l >= 0));
            int low = l > 0 || (!opposed && l == 0 && high);
            int offsets[2], n = 0;
            int a = l > cap ? cap : l, b = h > cap ? cap : h;
            if (low) offsets[n++] = opposed ? 256-2*a : 4*a;
            if (high) offsets[n++] = opposed ? 256+2*b : 4*b+2;
            for (int i=0; i<copies; ++i) {
                int cost = execute(code[i], words, stride, l, h, offsets, n);
                if (stride == 512)
                    assert(cost == clocks[i][low+2*high]+2*(l > 127)+2*(h > 127));
            }
            ++tested;
        }
    }
    printf("PASS %u logical pairs, stride %d; ordered loads, bounds, advances%s\n",
           tested, stride, stride == 512 ? ", both nominal path costs" : "");
    return 0;
}
