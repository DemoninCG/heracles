/* R14 witness only. Add to the state copied at every warm fork. */
typedef struct {
    HMove move[8];
    uint8_t pc[8];
} Recent;

static void remember(Recent *list, HMove m, uint8_t pc)
{
    int j=0;
    while (j<7 && !(list->pc[j]==pc && MV_TO88(list->move[j])==MV_TO88(m))) j++;
    while (j>0) {
        list->move[j]=list->move[j-1];
        list->pc[j]=list->pc[j-1];
        j--;
    }
    list->move[0]=m;
    list->pc[0]=pc;
}

typedef struct {
    unsigned id, seen;
    HMove cm;
    Recent last;
    ReplyRow row;
    HMove origin[64];
} View;

static View view[KEEP];
static int requested;

static void show_view(const View *v,uint8_t prior)
{
    int first=1;
    printf(",%u,[",v->cm);
    for (int i=0;i<8 && v->last.move[i];i++) {
        printf("%s[%u,%u]",i ? "," : "",v->last.pc[i],v->last.move[i]);
    }
    printf("],[");
    for (int t=0;t<64;t++) {
        uint8_t tag=v->row.tag[t];
        int x=v->row.value[t];
        if (x>0 && (tag&240)==prior) {
            assert(v->origin[t] && MV_TO64(v->origin[t])==t);
            printf("%s[%u,%d,%d,%u]",first ? "" : ",",tag&15,t,x,v->origin[t]);
            first=0;
        }
    }
    printf("]]");
}
