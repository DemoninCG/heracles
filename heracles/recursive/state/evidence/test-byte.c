#include <stdio.h>
#include <stdint.h>
#include <string.h>
static const uint8_t rc_first[] = {0, 0, 18, 36, 54, 72, 90, 0, 0, 108, 126, 144, 162, 180, 198, 0};
static const uint8_t rc_second[] = {0, 0, 3, 6, 9, 12, 15, 0, 0, 0, 3, 6, 9, 12, 15, 0};
static const int16_t rc_number[] = {0, -144, 64, 400};
static const uint8_t rc_next[] = {1, 1, 0, 3, 1, 1, 1, 2, 2, 1, 2, 3, 3, 2, 3, 3};

static inline int16_t rc_read(uint8_t cell,uint8_t first,uint8_t second)
{
    uint8_t delta=(uint8_t)(cell-(rc_first[first]+rc_second[second]));
    return delta<4 ? rc_number[delta] : 0;
}

static inline void rc_write(uint8_t *cell,uint8_t first,uint8_t second,int16_t bonus)
{
    uint8_t key=rc_first[first]+rc_second[second];
    uint8_t delta=(uint8_t)(*cell-key);
    int op=(bonus>0 ? 8 : 0) + ((bonus>=144 || bonus<=-144) ? 4 : 0);
    uint8_t off=rc_next[op+(delta<4 ? delta : 0)];
    *cell=off ? key+off : 0;
}
static const uint8_t rc_aged[] = {0, 0, 0, 2, 0, 0, 5, 0, 0, 8, 0, 0, 11, 0, 0, 14, 0, 0, 17, 0, 0, 20, 0, 0, 23, 0, 0, 26, 0, 0, 29, 0, 0, 32, 0, 0, 35, 0, 0, 38, 0, 0, 41, 0, 0, 44, 0, 0, 47, 0, 0, 50, 0, 0, 53, 0, 0, 56, 0, 0, 59, 0, 0, 62, 0, 0, 65, 0, 0, 68, 0, 0, 71, 0, 0, 74, 0, 0, 77, 0, 0, 80, 0, 0, 83, 0, 0, 86, 0, 0, 89, 0, 0, 92, 0, 0, 95, 0, 0, 98, 0, 0, 101, 0, 0, 104, 0, 0, 107, 0, 0, 110, 0, 0, 113, 0, 0, 116, 0, 0, 119, 0, 0, 122, 0, 0, 125, 0, 0, 128, 0, 0, 131, 0, 0, 134, 0, 0, 137, 0, 0, 140, 0, 0, 143, 0, 0, 146, 0, 0, 149, 0, 0, 152, 0, 0, 155, 0, 0, 158, 0, 0, 161, 0, 0, 164, 0, 0, 167, 0, 0, 170, 0, 0, 173, 0, 0, 176, 0, 0, 179, 0, 0, 182, 0, 0, 185, 0, 0, 188, 0, 0, 191, 0, 0, 194, 0, 0, 197, 0, 0, 200, 0, 0, 203, 0, 0, 206, 0, 0, 209, 0, 0, 212, 0, 0, 215};

static void rc_age(uint8_t *cells)
{
    int j;
    for (j=0;j<4096;j++) cells[j]=rc_aged[cells[j]];
}

int main(void)
{
    uint8_t grid[4096];
    for (int j=0;j<4096;j++) grid[j]=(uint8_t)(j%217);
    rc_age(grid);
    fwrite(grid,1,sizeof grid,stdout);
    const int16_t signed_bonus[]={-16,-64,-144,-1200,16,64,144,1200};
    for (int a=1;a<=14;a++) if ((a&7)>=1 && (a&7)<=6) {
        for (int t=1;t<=6;t++) {
            int b=t+(a<8 ? 8 : 0);
            for (int cell=0;cell<=216;cell++) {
                uint16_t y=(uint16_t)rc_read(cell,a,b);
                putchar(y>>8); putchar(y&255);
                for (int i=0;i<8;i++) {
                    uint8_t x=(uint8_t)cell;
                    rc_write(&x,a,b,signed_bonus[i]);
                    putchar(x);
                }
            }
        }
    }
    return ferror(stdout);
}
