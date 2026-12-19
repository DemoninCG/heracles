/* D28. Included after the original network in the Mac build only.
 * No heap pointers in NnueAcc; a missing bank costs only the dispatch. */
typedef char edge_layout[(NNUE_H2==24 && sizeof(void *)==4 &&
    offsetof(NnueAcc,mv_from)==197 && offsetof(NnueAcc,mv_to_pc)==198 &&
    offsetof(NnueAcc,mv_to)==199 && offsetof(NnueAcc,cap_sq)==201) ? 1 : -1];
const int32_t *edge_direct[4096];

#if EDGE_MASK
uint32_t *edge_bank;
extern uint32_t *edge_memory(uint32_t bytes);

static int ordinary_edge(int pc, int from, int to)
{
    if (PC_TYPE(pc)!=PT_PAWN)
        return DELTA_ATK[128+to-from] & PC_ATK_BIT[pc];
    int step = pc==WP ? 16 : -16;
    int d = to-from;
    if (from<16 || from>=112 || to<16 || to>=112) return 0;
    return (d>=step-1 && d<=step+1) ||
           (d==2*step && (from>>4)==(pc==WP ? 1 : 6));
}
#endif

void init_edges(void)
{
    for (int i=0; i<12; ++i) {
        int pc = i%6+1+8*(i/6);
        for (int f=0; f<64; ++f)
            edge_direct[256*pc+SQ88_TBL[f]] = g_nnue_w0[i][f];
    }
#if EDGE_MASK
    uint32_t *root = edge_memory(EDGE_WORDS*4u);
    if (!root) return;
    uint32_t *base = root+4096;
    uint32_t *next = base+128;
    uint32_t *out = root+EDGE_DIRECTORY;
    memset(root,0,EDGE_DIRECTORY*4u);
    for (int i=0; i<12; ++i) {
        int pt = i%6+1, pc = pt+8*(i/6);
        int enabled = EDGE_MASK & (1u<<(pt-1));
        for (int f=0; f<64; ++f) {
            int from = SQ88_TBL[f];
            /* A pair of origins occupies 128 pointers, not 256. */
            uint32_t *row = enabled ? next+128*(f/2)+8*(f&1) : base;
            root[256*pc+from] = (uint32_t)(uintptr_t)row;
            if (!enabled) continue;
            for (int t=0; t<64; ++t) {
                int to = SQ88_TBL[t];
                if (!ordinary_edge(pc,from,to)) continue;
#if EDGE_INVERSE
                if (pt!=PT_PAWN && t<f) {
                    const uint32_t *other = next+128*(t/2)+8*(t&1);
                    row[to] = 0u-other[from];
                    continue;
                }
#endif
                if (root+EDGE_WORDS-out<NNUE_H2) return;
                row[to] = (uint32_t)(uintptr_t)out;
                for (int k=0; k<NNUE_H2; ++k)
                    *out++ = (uint32_t)g_nnue_w0[i][t][k] - (uint32_t)g_nnue_w0[i][f][k];
            }
        }
        if (enabled) next += 4096;
    }
    if (next==root+EDGE_DIRECTORY && out==root+EDGE_WORDS) edge_bank = root;
#endif
}
