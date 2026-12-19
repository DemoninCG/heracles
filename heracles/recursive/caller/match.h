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
