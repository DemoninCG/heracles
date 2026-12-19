/* D35: report only. Even a successful proposed bridge cannot return a score. */
static int contains(const Dependencies *d, uint32_t key)
{
    unsigned i = key & 4095;
    return (d->bits[i >> 6] >> (i & 63)) & 1;
}

static Detail classify(const Board *b, const TTEntry *e)
{
    const Writer *w = writer(e);
    const Dependencies *s = audit_slot(e);
    int virtual = b->rep_start > b->ply;
    int mask = w->raw;
    int span = mask ? (mask<0x2000 ? 1 : mask>>12) : 0;
    int own = s->synthetic && s->span>=4 && contains(s,b->hash);
    int hit = 0, bits = 0, single = 0;
    assert(w->clock==(unsigned)s->clock && w->low==b->hash);
    assert(!s->synthetic || e->context==PROOF_PASS+s->clock);
    assert(b->ply<MAX_GAME_HIST && b->halfmove<100 && g_mask==65535);

    /* Two tests in parallel over the actual target history. Use the
     * shadow's own maximum distance, not the stored high nibble. */
    for (int d=1; d<=b->halfmove && d+b->rep_start<=b->ply; ++d) {
        int first = (d&1) ? 1 : 2;
        if (first+d<4) first += 2;
        uint32_t past = b->hist_hash[b->ply-d];
        if (first<=s->span) hit |= contains(s,past);
        if (first<=span) {
            bits |= proof_bit(past);
            single |= !((past^mask)&4095);
        }
    }
    int test = 0;
    if ((s->synthetic || virtual) && mask<PROOF_LONG &&
        span+s->clock<100 && span+b->halfmove<100 &&
        (!s->synthetic || span<4 || !(mask & proof_bit(b->hash)))) {
        TTEntry clean = *e;
        clean.context = mask;
        clean.flags_age = TT_EXACT; /* do not spend a sign permission */
        if (virtual || proof_usable(&clean,b)) {
            assert(!s->draw && s->span<=span && s->span+s->clock<100);
            assert(!own && !hit && s->span+b->halfmove<100);
            test = span==0 ? 3 : span<=3 ? 2 : 1;
        }
    }
    return (Detail){s->synthetic,virtual,s->clock,b->halfmove,mask,e->context,
                    s->span,s->draw,own,hit,bits,single,last_reason,test,e->depth};
}

static void detail_line(unsigned start, const Detail *x)
{
    fprintf(stderr,"V %u %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d\n",
            start,x->from,x->to,x->source,x->target,x->raw,x->saved,x->span,x->draw,
            x->own,x->hit,x->bits,x->single,x->reason,x->test,x->depth);
}
