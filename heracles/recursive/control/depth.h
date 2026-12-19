/* From R01's probe, with a common initial state over budgets, negative
 * and positive jitter, and an unconditional new-write offset. */
static void probe(void)
{
    snapshot();
    printf("[");
    const int limits[]={1536,24576,98304};
    for (int i=0;i<3;i++) {
        int cap=limits[i];
        if (i) printf(",");
        SearchResult base=fork_search(cap,1,0,0);
        int id=sent_tag, n=used, ctrl=0;
        printf("["); show(base); printf(",%d,",n);
        show(fork_search(cap-cap/12,0,0,0)); printf(",");
        show(fork_search(cap+cap/12,0,0,0)); printf(",");
        flat=1;
        show(fork_search(cap,0,0,0));
        flat=0;
        if (id) {
            Site s=logbook[abs(id)];
            assert((id>0 ? s.score : -s.score)==base.score);
            assert((live.side==s.side)==(id>0));
            uint32_t low=0;
            for (int j=1;j<=n;j++) {
                Site v=logbook[j];
                if (v.iteration!=s.iteration || v.side!=s.side ||
                        (v.hash==s.hash && v.hi==s.hi)) continue;
                uint32_t rank=(v.hash^s.hash)*2654435761u+j;
                if (!ctrl || rank<low) { ctrl=j; low=rank; }
            }
            printf(","); site(id);
            SearchResult z=fork_search(cap,0,abs(id),0);
            assert(!memcmp(&z,&base,sizeof base));
            const int edits[]={-48,-4,4,48};
            for (int j=0;j<4;j++) {
                printf(","); show(fork_search(cap,0,abs(id),edits[j]));
            }
            if (ctrl) {
                printf(","); site(ctrl);
                for (int v=-48;v<=48;v+=96) {
                    printf(","); show(fork_search(cap,0,ctrl,v));
                }
            }
        }
        printf("]");
    }
    puts("]");
    restore();
}
