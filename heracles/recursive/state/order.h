/* Ask both teachers before X01 takes A. No array writes from either. */
if (active && !asked && eligible && idx>q_spec_end) {
    asked=1;
    offers++;
    uint8_t pc=b->sq[MV_FROM88(cand)];
    int ca=reply_value(row,prior,pc,cand);
    int xa=compressed(row,prior,pc,cand);
    int best[2]={m_hist+4*ca,m_hist+4*xa};
    int rival[2][6]={{0}};
    for (int j=idx;j<cnt;j++) {
        HMove q=moves[j];
        if (q==tt_move || q==k0 || q==k1 || q==cm) continue;
        int h=(j<q_pos_end || j>=q_neg_start) ? scores[j] : 0;
        assert(h<=m_hist);
        uint8_t piece=b->sq[MV_FROM88(q)];
        int c=reply_value(row,prior,piece,q);
        int x=compressed(row,prior,piece,q);
        for (int i=0;i<2;i++) {
            int value=h+4*(i ? x : c);
            if (value<=best[i]) continue;
            best[i]=value;
            HMove prev=c>0 ? winner[row-g_ctx.reply][MV_TO64(q)] : 0;
            assert(c<=0 || (prev && MV_TO88(q)==MV_TO88(prev)));
            int slot[6]={q,j,h,c,x,prev};
            memcpy(rival[i],slot,sizeof slot);
        }
    }
    if (rival[0][0] || rival[1][0]) {
        printf("O %u %d %d %d %d %d",cand,m_hist,ca,xa,legal,b->phase);
        for (int i=0;i<2;i++) {
            int *v=rival[i];
            for (int j=0;j<6;j++) printf(" %d",v[j]);
            printf(" %d",v[0] && accept(i ? xa : ca,m_hist-v[2],legal,b->phase));
        }
        putchar('\n');
    }
}
