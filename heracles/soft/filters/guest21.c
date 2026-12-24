/* Keep raw output and Board canaries even when the EP field is
 * deliberately inconsistent with the contents of that square. */
extern int p21_before(const Board *, HMove *, int);

static int pawn_cases(int side)
{
    static Board b, old;
    HMove actual[MV_STRIDE+2], ref[MV_STRIDE+2];
    int total=0, f=side ? -16 : 16;
    for (int i=0; i<64; ++i) {
        int x=SQ88_TBL[i], y=x+f;
        for (int j=0; j<24; ++j) {
            board_clear(&b);
            b.side=side;
            int king=side ? 119 : 0;
            if (king==x) king^=7;
            b.sq[king]=MAKE_PC(side,PT_KING);
            b.nplist[side][0]=king;
            b.npcount[side]=1;
            b.sq[x]=MAKE_PC(side,PT_PAWN);
            b.pwlist[side][0]=x;
            b.pwcount[side]=1;
            for (int d=-1; d<=1; ++d) {
                int target=y+d;
                if (target<0 || target>=128 || SQ_OFFBOARD(target)) continue;
                int v=(j/4+d+3)%3;
                if (v) b.sq[target]=MAKE_PC(side^(v==2),1+j%6);
            }
            int ep=y+((j&1)?1:-1);
            if (j%4<2 && ep>=0 && ep<128 && !SQ_OFFBOARD(ep)) b.ep_sq=ep;
            else if (j%4==2) b.ep_sq=0;
            /* Force both kinds of backedge, including mixed paths. */
            int more[3]={side ? 18 : 98, 51, side ? 22 : 102};
            for (int k=0; k<3; ++k) {
                int s=more[k];
                if (s==x || (s>=y-1 && s<=y+1)) continue;
                b.sq[s]=MAKE_PC(side,PT_PAWN);
                b.pwlist[side][b.pwcount[side]++]=s;
            }
            memcpy(&old,&b,sizeof b);
            memset(actual,0x5a,sizeof actual);
            memcpy(ref,actual,sizeof ref);
            int n=p21_before(&b,ref+1,-1);
            if (n<0 || n>MV_STRIDE || memcmp(&old,&b,sizeof b)) return 0;
            if (dirty_gen(&b,actual+1,-1)!=n || memcmp(actual,ref,sizeof ref) ||
                memcmp(&old,&b,sizeof b)) return 0;
            ++total;
        }
    }
    return total;
}
