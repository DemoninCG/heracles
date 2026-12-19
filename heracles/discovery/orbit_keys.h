/* D41 host prototype. A bit can veto a rescue, never establish a move. */
static uint8_t orbit_delta[2][2][8192];
static uint16_t orbit_pair[4096];

static uint64_t square_key(int pc, int sq)
{
    const PcSqEntry *e = &PCSQ_TBL[pc][sq];
    return ((uint64_t)e->zob_hi << 32) | e->zob;
}

static void orbit_mark(unsigned us, int a, int b, uint64_t transition, int castle)
{
    transition ^= ((uint64_t)ZOB_SIDE_HI << 32) | ZOB_SIDE;
    for (int rights=0; rights<16; ++rights) {
        if (castle && !(rights & castle)) continue;
        int after = rights & CASTLE_MASK[a] & CASTLE_MASK[b];
        uint64_t step = transition ^ ZOB_CASTLE[after] ^ ZOB_CASTLE[rights]
                     ^ ((uint64_t)(ZOB_CASTLE_HI[after] ^ ZOB_CASTLE_HI[rights]) << 32);
        unsigned k = step & 65535;
        orbit_delta[!!rights][us][k >> 3] |= 1u << (k & 7);
#ifdef ORBIT_DUMP
        printf("%u %d %llu\n",us,rights,(unsigned long long)step);
#endif
    }
}

static void orbit_tables(void)
{
    for (int us=0; us<2; ++us) {
        for (int pt=PT_KNIGHT; pt<=PT_KING; ++pt) {
            int pc = MAKE_PC(us,pt);
            for (int i=0; i<64; ++i) for (int j=i+1; j<64; ++j) {
                int a=SQ88_TBL[i], b=SQ88_TBL[j];
                if (DELTA_ATK[128+b-a] & PC_ATK_BIT[pc])
                    orbit_mark(us,a,b,square_key(pc,a)^square_key(pc,b),0);
            }
        }
        int home = us ? SQ_E8 : SQ_E1;
        int k=MAKE_PC(us,PT_KING), r=MAKE_PC(us,PT_ROOK);
        for (int side=0; side<2; ++side) {
            int end=home+(side ? -2 : 2);
            uint64_t move = square_key(k,home)^square_key(k,end)
                          ^ square_key(r,home+(side ? -4 : 3))^square_key(r,home+(side ? -1 : 1));
            orbit_mark(us,home,end,move,1<<(2*us+side));
        }
    }
    for (unsigned mask=0; mask<4096; ++mask) {
        unsigned unfolded=mask | ((mask&15)<<12);
        for (unsigned u=0; u<16; ++u) if ((unfolded>>u)&1)
            for (unsigned v=0; v<16; ++v) if ((unfolded>>v)&1)
                orbit_pair[mask] |= 1u << (u^v);
    }
}

#ifdef ORBIT_DUMP
int main(void)
{
    board_init_tables();
    orbit_tables();
    assert(fwrite(orbit_delta,1,sizeof orbit_delta,stderr)==sizeof orbit_delta);
    for (int i=0; i<4096; ++i) {
        fputc(orbit_pair[i]>>8,stderr);
        fputc(orbit_pair[i]&255,stderr);
    }
    return 0;
}
#endif
