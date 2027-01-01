/* Exact score changes for an integer sweep on a pair of selected leaves.
 * Each feature has one posting per affected PAIR with a mask of its four
 * views. No differentiation or floating approximation of the table lookup. */
#include <assert.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

enum { H=112, FEATURES=768, LEVELS=128, VIEWS=4 };
typedef struct {
    int16_t group,sigma,side[2],head[2],base[2],mat[2];
    float weight,delta[2];
    uint8_t pc[2][64];
} Pair;
typedef struct {
    int16_t bias[8],output[16][H][128],b0[H],w[FEATURES][H];
} Net;
typedef struct {
    int16_t a[4];
    uint8_t v[4];
    int16_t group,sigma;
    double weight,err[2];
} Frame;
typedef struct {
    int16_t raw[4][H];
} Sums;
typedef struct { int16_t up,down; } Slope;
_Static_assert(sizeof(Pair)==160 && sizeof(Net)==631024,"disk format");
static Net net,original;
static Pair *pairs;
static Frame *frame;
static Sums *initial;
static uint32_t *posting[FEATURES],counts[FEATURES];
static uint8_t *possible;
static uint16_t order[H][FEATURES+1];
static Slope slope[16][H][128];
static size_t n;
static double anchor,contrast,z;

static void *storage(size_t count,size_t size) {
    void *p=calloc(count?count:1,size);
    if (!p) {perror("calloc");exit(2);}
    return p;
}
static void input(const char *name,void *out,size_t size) {
    FILE *f=fopen(name,"rb");
    if (!f || fread(out,1,size,f)!=size || fgetc(f)!=EOF || fclose(f)) {
        fprintf(stderr,"Invalid input: %s\n",name);exit(2);
    }
}
static int clip(int a) { return a<0?0:a>127?127:a; }
static int squares(const uint8_t *pc,int side,int which,uint16_t *list) {
    int view=side^which,flip=view?56:0;
    int king=6+8*view;
    int found=0;
    for (int k=0;k<64;k++) if (pc[k]==king) {
        if (k&4) flip^=7;
        found++;
    }
    assert(found==1);
    int total=0;
    for (int k=0;k<64;k++) if (pc[k]) {
        int typ=(pc[k]^8*view);
        assert((typ&7)>0 && (typ&7)<7 && total<32);
        list[total++]=(uint16_t)(64*((typ&7)-1+6*(typ>>3))+(k^flip));
    }
    return total;
}

/* Called once to build raw activations and twice to form packed incidence. */
static void prepare(void) {
    for (int v=0;v<16;v++) for (int j=0;j<H;j++) for (int k=0;k<128;k++) {
        const int16_t *lut=net.output[v][j];
        int up=lut[clip(k+1)]-lut[k], down=lut[clip(k-1)]-lut[k];
        assert(abs(up)<32768 && abs(down)<32768);
        slope[v][j][k]=(Slope){up,down};
    }
    uint8_t mask[FEATURES]={0};
    for (int pass=0;pass<2;pass++) {
        if (pass) for (int k=0;k<FEATURES;k++) {
            posting[k]=storage(counts[k],sizeof(uint32_t));
            counts[k]=0;
        }
        for (size_t i=0;i<n;i++) {
            const Pair *p=pairs+i;
            Frame *f=frame+i;
            assert(!i || p->group>=pairs[i-1].group);
            assert(abs(p->sigma)==1 && p->weight>0);
            f->group=p->group;
            f->sigma=p->sigma;
            f->weight=p->weight;
            uint16_t active[128];
            int length=0;
            for (int a=0;a<2;a++) {
                assert(p->head[a]>=0 && p->head[a]<8 && (unsigned)p->side[a]<2);
                int value=net.bias[p->head[a]];
                f->err[a]=-16.*p->delta[a];
                for (int t=0;t<2;t++) {
                    int v=2*a+t;
                    uint16_t list[32];
                    int count=squares(p->pc[a],p->side[a],t,list);
                    int16_t *sum=initial[i].raw[v];
                    if (!pass) memcpy(sum,net.b0,sizeof net.b0);
                    f->v[v]=(uint8_t)(2*p->head[a]+t);
                    for (int k=0;k<count;k++) {
                        int id=list[k];
                        if (!mask[id]) active[length++]=(uint16_t)id;
                        mask[id]|=1<<v;
                        if (!pass) for (int j=0;j<H;j++) sum[j]+=net.w[id][j];
                    }
                    if (!pass) for (int j=0;j<H;j++) value+=net.output[f->v[v]][j][clip(sum[j])];
                }
                if (!pass) assert((value>>4)+p->mat[a]==p->base[a]);
            }
            for (int t=0;t<length;t++) {
                int k=active[t];
                if (pass) posting[k][counts[k]]=(uint32_t)(16*i+mask[k]);
                counts[k]++;
                mask[k]=0;
            }
        }
    }
}

static double loss(const Frame *f,double x,double y) {
    double diff=x-f->sigma*y;
    return f->weight*(anchor*(x*x+y*y)+contrast*diff*diff);
}
static double total(void) {
    double value=0;
    for (size_t i=0;i<n;i++) value+=loss(frame+i,frame[i].err[0],frame[i].err[1]);
    return value;
}

/* An independent recomputation checks even the changes hidden by the final
 * right shift. The optimizer evaluates the exact pre-shift correction. */
static void rescore(void) {
    for (size_t i=0;i<n;i++) {
        const Pair *p=pairs+i;
        const Frame *f=frame+i;
        for (int a=0;a<2;a++) {
            int delta=0;
            for (int t=0;t<2;t++) {
                int v=2*a+t;
                uint16_t list[32];
                int count=squares(p->pc[a],p->side[a],t,list);
                int sum[H];
                for (int j=0;j<H;j++) sum[j]=net.b0[j];
                for (int k=0;k<count;k++) for (int j=0;j<H;j++) sum[j]+=net.w[list[k]][j];
                for (int j=0;j<H;j++) {
                    const int16_t *curve=net.output[f->v[v]][j];
                    delta+=curve[clip(sum[j])]-curve[clip(initial[i].raw[v][j])];
                }
            }
            assert(fabs(delta-16.*p->delta[a]-f->err[a])<1e-6);
        }
    }
}

static inline int jump(const Frame *f,int lane,int v,int mask,int *down) {
    if (!(mask&(1<<v)) || (unsigned)f->a[v]>=128) return 0;
    Slope a=slope[f->v[v]][lane][f->a[v]];
    *down+=a.down;
    return a.up;
}
static inline double benefit(const Frame *f,int x,int y) {
    double a=f->err[0],b=f->err[1],d=x-f->sigma*y;
    return -f->weight*(anchor*((2*a+x)*x+(2*b+y)*y)+contrast*d*(2*(a-f->sigma*b)+d));
}

typedef struct {
    double gain[2],norm[2];
    int choice;
} Test;

static Test evaluate(int lane,int feature) {
    double a=0,b=0,x=0,y=0,u=0,v=0;
    int group=-1;
    const uint32_t *ids=posting[feature];
    for (unsigned j=0;j<counts[feature];j++) {
        unsigned code=ids[j],i=code>>4;
        int mask=code&possible[i];
        if (!mask) continue;
        const Frame *f=&frame[i];
        int dx=0,dy=0;
        int px=jump(f,lane,0,mask,&dx);
        px+=jump(f,lane,1,mask,&dx);
        int py=jump(f,lane,2,mask,&dy);
        py+=jump(f,lane,3,mask,&dy);
        if (!(px|py|dx|dy)) continue;
        if (f->group!=group) {
            a+=x; b+=y; u+=x*x; v+=y*y;
            x=y=0.;
            group=f->group;
        }
        x+=benefit(f,dx,dy);
        y+=benefit(f,px,py);
    }
    a+=x; b+=y; u+=x*x; v+=y*y;
    double left=sqrt(u),right=sqrt(v);
    int choice=0;
    if (a>z*left+1e-8) choice=-1;
    if (b>z*right+1e-8 && (!choice || b>a)) choice=1;
    return (Test){{a,b},{left,right},choice};
}

static void apply(int lane,int feature,int step) {
    net.w[feature][lane]+=step;
    const uint32_t *ids=posting[feature];
    for (unsigned j=0;j<counts[feature];j++) {
        unsigned code=ids[j],i=code>>4;
        int mask=code&possible[i];
        if (!mask) continue;
        Frame *f=&frame[i];
        for (int v=0;v<4;v++) if (mask&(1<<v)) {
            int a=f->a[v];
            const int16_t *t=net.output[f->v[v]][lane];
            f->a[v]+=step;
            f->err[v/2]+=t[clip(a+step)]-t[clip(a)];
        }
    }
}

int main(int argc,char **argv) {
    if (argc!=10) return 2;
    input(argv[1],&net,sizeof net);
    original=net;
    input(argv[2],order,sizeof order);
    n=(size_t)strtoul(argv[4],NULL,10);
    if (!n || n>2000000) return 2;
    anchor=atof(argv[5]);contrast=atof(argv[6]);z=atof(argv[7]);
    assert(anchor>0 && contrast>=0 && z>=0);
    pairs=storage(n,sizeof(*pairs));
    initial=storage(n,sizeof(*initial));
    frame=storage(n,sizeof(*frame));
    possible=storage(n,1);
    input(argv[3],pairs,n*sizeof(*pairs));
    prepare();
    double start=total(),improvement=0;
    FILE *log=fopen(argv[8],"wb");
    if (!log) return 2;
    int changed=0;
    uint8_t done[H]={0};
    for (int pos=0;pos<H;pos++) {
        const uint16_t *row=order[pos];
        int lane=row[0];
        assert(lane<H && !done[lane]);
        done[lane]=1;
        for (size_t i=0;i<n;i++) {
            uint8_t mask=0;
            for (int v=0;v<4;v++) {
                int a=initial[i].raw[v][lane];
                frame[i].a[v]=(int16_t)a;
                /* Up to 32 independent increments can still intervene. */
                if (a>=-31 && a<=158) mask|=1<<v;
            }
            possible[i]=mask;
        }
        uint8_t seen[FEATURES]={0};
        for (int j=1;j<=FEATURES;j++) {
            int k=row[j];
            assert(k<FEATURES && !seen[k]);
            seen[k]=1;
            Test t=evaluate(lane,k);
            if (!t.choice) continue;
            int index=t.choice>0;
            fprintf(log,"%d %d %d %.17g %.17g\n",lane,k,t.choice,t.gain[index],t.norm[index]);
            improvement+=t.gain[index];
            apply(lane,k,t.choice);
            ++changed;
        }
    }
    if (fclose(log)) return 2;
    rescore();
    double end=total();
    assert(end<=start+1e-6 && fabs(start-end-improvement)<1e-8*start+1e-6);
    for (int k=0;k<FEATURES;k++) for (int j=0;j<H;j++)
        assert(abs(net.w[k][j]-original.w[k][j])<=1);
    FILE *f=fopen(argv[9],"wb");
    if (!f || fwrite(&net,sizeof net,1,f)!=1 || fclose(f)) return 2;
    printf("%d %.15g %.15g %.15g\n",changed,start/256,end/256,improvement/256);
    return 0;
}
