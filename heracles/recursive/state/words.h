/* Host observer. A single fork per process, so no restore of the log. */
typedef struct {
    char *text;
    unsigned n, cap, ages;
} Word;
static Word words[64][64];
static unsigned active, queries, blank;

static void append(Word *w, int ch)
{
    if (w->n+2>w->cap) {
        w->cap=w->cap ? 2*w->cap : 32;
        w->text=realloc(w->text,w->cap);
        assert(w->text);
    }
    w->text[w->n++]=(char)ch;
    w->text[w->n]=0;
}

static void write_word(ReplyRow *row,int t,uint8_t tag,int bonus)
{
    Word *w=&words[row-g_ctx.reply][t];
    if (row->tag[t]!=tag) w->n=0;
    w->ages=0;
    int b=abs(bonus),d=1;
    while (d<=9 && HIST_BONUS[d]!=b) d++;
    assert(d<=9);
    append(w,(bonus>0 ? 'a' : 'A')+d-1);
}

static void age_word(int f,int t)
{
    Word *w=&words[f][t];
    if (!w->n) return;
    if (++w->ages==7) {
        assert(!g_ctx.reply[f].value[t]);
        w->n=0;
    } else append(w,'.');
}

static void see(ReplyRow *row,uint8_t prior,uint8_t pc,HMove m,int h,int r,int max)
{
    int t=MV_TO64(m);
    Word *w=&words[row-g_ctx.reply][t];
    int c=reply_value(row,prior,pc,m);
    queries++;
    if (row->tag[t]!=(prior|pc) || !w->n) {
        assert(!c);
        blank++;
    } else {
        printf("%s %d %d %d %d\n",w->text,h,r,max,c);
    }
}
