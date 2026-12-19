/* Same byte stream on the G host and the private interpreter lab. */
#ifdef __m68k__
extern int checked_exchange(const Board *, HMove, int16_t);
extern uint32_t *edge_bank;
#else
#define checked_exchange see_ge
#endif

static uint32_t check_exchange(const uint8_t *data, uint32_t size)
{
    static Board b, pristine;
    uint8_t before[440]; /* guards, lists, reverse map, side through halfmove */
    uint32_t count=0;
    const uint8_t *end=data+size;
    board_clear(&pristine);
    while (data<end) {
        HMove m=(data[0]<<8)+data[1];
        int16_t margin=(int16_t)((data[2]<<8)+data[3]);
        int expect=data[5], n=data[6];
        memcpy(&b,&pristine,sizeof before);
        b.side=data[4];
        data+=7;
        for (int i=0; i<n; i++) {
            int s=*data++, p=*data++, c=p>>3;
            b.sq[s]=p;
            if ((p&7)!=1) {
                b.pidx[s]=b.npcount[c];
                b.nplist[c][b.npcount[c]++]=s;
            }
        }
        memcpy(before,&b,sizeof before);
        if (checked_exchange(&b,m,margin)!=expect) return count;
        if (memcmp(&b,before,sizeof before)) return 0x80000000u+count;
        ++count;
    }
    return data==end ? count : 0xffffffffu;
}

#ifndef __m68k__
int main(void)
{
    static uint8_t buf[131072];
    board_init_tables();
    size_t n=fread(buf,1,sizeof buf,stdin);
    printf("%u\n",check_exchange(buf,n));
    return 0;
}
#endif
