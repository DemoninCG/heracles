/* D42. Only after a failed stock score probe inside AB. The full entry
 * still represents the score. A grant does not shrink its proof. */
static unsigned wake_root_rights;

static int wake_cut(const Board *b, const TTEntry *e, int ply, int depth,
                    int pv, Score alpha, Score beta)
{
    if (!ply || pv || e->depth<depth || depth<1) return 0;
    Score s = tt_score_to_search(e->score,ply);
    int f = TT_FLAG(e);
    if (f!=TT_EXACT && !(f==TT_LOWER && s>=beta) && !(f==TT_UPPER && s<=alpha))
        return 0;
    unsigned word = e->context;
    if (!word || (word>=4096 && word<8192) || word>=12288) return 0;
    int span = word<4096 ? 1 : 2;
    if (g_mask!=65535 || b->ply>=MAX_GAME_HIST || b->rep_start>b->ply ||
        b->ep_sq!=SQ_NONE || b->halfmove+span>=100) return 0;
    int left = b->ply-b->rep_start;
    if (left>b->halfmove) left=b->halfmove;
    for (int d=4-span; d<=left; d+=3-span) {
        unsigned older = b->hist_hash[b->ply-d];
        if (!(word & proof_bit(older))) continue;
        if (d&1) {
            unsigned k = (older^b->hash)&65535;
            if (orbit_delta[!!b->castle][b->side][k>>3] & (1u<<(k&7))) return 0;
        } else {
            if (d!=2 || wake_root_rights || ply<3 || b->halfmove<3) return 0;
            if (word & proof_bit(b->hash^b->hist_hash[b->ply-1]^older)) return 0;
        }
    }
    return 1;
}
