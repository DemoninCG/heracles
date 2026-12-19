/* D37. White offsets are supplied in piece-major, then square64 order.
 * Each live destination owns exactly one cell. Impossible destinations
 * may alias; promotions always use base, a dedicated all-zero row. */
    uint32_t *root = edge_memory(4u*EDGE_WORDS + 131072u);
    if (!root) return;
    uint32_t *base = root+4096;
    uint32_t *plane = base+128;
    uint32_t *out = root+EDGE_DIRECTORY;
    memset(root,0,4u*EDGE_DIRECTORY);
    memset(root+EDGE_WORDS,0,131072u);
    for (int i=0; i<12; ++i) {
        int pt = i%6+1, pc = pt+8*(i/6);
        const int16_t *offsets = edge_offset+64*(pt-1);
        for (int f=0; f<64; ++f) {
            int from = SQ88_TBL[f];
            int shift = offsets[i<6 ? f : 63-f];
            uint32_t *row = base;
            if (shift>=0) {
                if (i>=6) shift = 2*EDGE_WIDTH-120-shift;
                row = plane+shift;
            }
            root[256*pc+from] = (uint32_t)(uintptr_t)row;
            if (shift<0) continue;
            for (int t=0; t<64; ++t) {
                int to = SQ88_TBL[t];
                if (!ordinary_edge(pc,from,to)) continue;
                if (row[to]) return;
                if (pt!=PT_PAWN && t<f) {
                    const uint32_t *other = (const uint32_t *)(uintptr_t)root[256*pc+to];
                    if (!other[from]) return;
                    row[to] = 0u-other[from];
                    continue;
                }
                if (root+EDGE_WORDS-out<NNUE_H2) return;
                row[to] = (uint32_t)(uintptr_t)out;
                for (int k=0; k<NNUE_H2; ++k)
                    *out++ = (uint32_t)g_nnue_w0[i][t][k] - (uint32_t)g_nnue_w0[i][f][k];
            }
        }
    }
    if (out==root+EDGE_WORDS) edge_bank = root;
