/* Passive fixed-count observer for pr_history.inc. Rescan the original keys,
 * read the original unscaled cells, and leave all four board lists untouched. */
static const int weight[6]={15,11,13,13,9,9};
static int gravity(int old,int bonus) {
    int16_t x=old;
    ram_grav(&x,bonus,1024,10);
    return x;
}
static void cells(const Board *b,int ply,int *id) {
    int last=path[ply-1].destination;
    for (int j=0;j<4;j++) id[j]=((2*j+b->side)<<14)+ram_hash_key(b,j);
    for (int i=0;i<2;i++) {
        int prev=path[ply-(2<<i)].destination;
        id[4+i]=last && prev ? ((8+i)<<14)+(((prev<<4)^last)&16383) : -1;
    }
}
static int observed_cell(const Board *b,int j,int id) {
    int side=b->side,k=id&16383;
    if (j==0) return ram_mem.corr_pawn[side][k];
    if (j==1) return ram_mem.corr_minor[side][k];
    if (j<4) return ram_mem.corr_nonpawn[side][j-2][k];
    return ram_mem.corr_cont[j-4][k];
}
static int observed_sum(const Board *b,const int *id) {
    int sum=0;
    for (int i=0;i<6;i++) if (id[i]>=0) sum+=weight[i]*observed_cell(b,i,id[i]);
    return sum;
}
#include "route.h"
#ifndef TRANSFER
#ifdef WHOLE
#include "whole.h"
#endif
static void observe_write(const Board *b,int ply,int depth,int error,int q) {
    int id[6],bonus[6]={q,q*150/128,q*186/128,q*186/128,q*140/128,q*140/128};
    cells(b,ply,id);
    route_write(b,ply,depth,error,id,bonus);
}
#endif
