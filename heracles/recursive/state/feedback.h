/* R16. The same parent sample is restored once for each trajectory.
 * Pre-clamp inputs include the child check adjustment in all three. */
typedef struct {
    unsigned serial, node, hash, hi;
    int ply, move, h, r, cap, dense, compact, reductions[3];
} First;
typedef struct {
    unsigned queries, small[3], large[3];
    First first[3];
} Counts;
static Counts counts;
static int strategy=-1;
static int adjust(int h,int r,int cap,int c)
{
    int value=r-((h+4*c)>>11);
    return value<0 ? 0 : value>cap ? cap : value;
}
static int record_adjustment(int h,int r,int cap,int dense,int compact,
                             int ply,HMove m,unsigned hash,unsigned hi)
{
    int change[3]={0,dense,compact};
    int base=adjust(h,r,cap,0),d=adjust(h,r,cap,dense),x=adjust(h,r,cap,compact);
    int a[3]={base,base,d},b[3]={d,x,x};
    counts.queries++;
    for (int k=0;k<3;k++) {
        counts.small[k]+=b[k]<a[k];
        counts.large[k]+=b[k]>a[k];
        if (b[k]!=a[k] && !counts.first[k].serial) {
            counts.first[k]=(First){counts.queries,node_count(),hash,hi,ply,m,h,r,cap,dense,compact,{base,d,x}};
        }
    }
    return (h+4*change[strategy])>>11;
}
