static const uint8_t rc_first[] = {0, 0, 18, 36, 54, 72, 90, 0, 0, 108, 126, 144, 162, 180, 198, 0};
static const uint8_t rc_second[] = {0, 0, 3, 6, 9, 12, 15, 0, 0, 0, 3, 6, 9, 12, 15, 0};
static const int16_t rc_number[] = {0, 1024, 1024, 1600, 0, -400, -2400, 576, 0, -1024, -576, -400, 0, -4000, -1600, -1024};
static const uint8_t rc_next[] = {1, 1, 2, 3, 1, 1, 0, 2, 2, 2, 2, 3, 3, 3, 3, 3};

static inline int16_t rc_read(uint8_t cell,uint8_t first,uint8_t second,int depth)
{
    uint8_t delta=(uint8_t)(cell-(rc_first[first]+rc_second[second]));
    return delta<4 ? rc_number[4*(depth-3)+delta] : 0;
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
