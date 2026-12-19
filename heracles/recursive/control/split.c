/* Offline exact four-symbol partition. Read a pair of utilities for
 * each subset: reserved (keep) and flexible. No engine dependencies. */
#include <assert.h>
#include <math.h>
#include <stdio.h>

enum { LIMIT=1<<16 };
static double value[LIMIT][2],best[LIMIT][2];
static int choice[LIMIT][2];

int main(void)
{
    int n;
    while (scanf("%d",&n)==1) {
        assert(n>=4 && n<=16);
        int all=(1<<n)-1;
        for (int s=1;s<=all;s++) {
            assert(scanf("%lf%lf",&value[s][0],&value[s][1])==2);
            best[s][0]=best[s][1]=-INFINITY;
            /* Every nonempty proper subset a; complementary b is free
             * to choose either action for each depth. */
            for (int a=(s-1)&s;a;a=(a-1)&s) {
                int b=s^a;
                for (int j=0;j<2;j++) {
                    double v=value[a][j]+value[b][1];
                    if (v>best[s][j]) {
                        best[s][j]=v;
                        choice[s][j]=a;
                    }
                }
            }
        }
        int pick=0;
        double high=-INFINITY;
        for (int s=1;s<all;s++) {
            double v=best[s][0]+best[all^s][1];
            if (v>high) {
                high=v;
                pick=s;
            }
        }
        assert(pick);
        int a=choice[pick][0],c=choice[all^pick][1];
        printf("%d %d %d %d %.17g\n",a,pick^a,c,all^pick^c,high);
    }
    return !feof(stdin) || ferror(stdout);
}
