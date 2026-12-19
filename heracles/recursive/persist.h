/* PROGRAMS */
static int mode, hi, cell, amount, serial, visits, prior, changes, observed;
static unsigned key;

static Score intercept(const Board *b, Score sc)
{
    if (!mode) return sc;
    const NnueAcc *a=b->acc ? b->acc : g_nnue_acc;
    int address=addr(b,a);
    int v=model(b,a,sc);
    int match=b->hash==key && b->hash_hi==hi;
    observed++;
    if (match) {
        if (mode==1 && observed==serial) assert(address==cell && v-sc==amount);
        visits++;
    }
    int apply=mode==5 || (mode==4 && codebook[cell/8]==codebook[address/8])
              || (mode==3 && address==cell) || (mode==2 && match && visits==1);
    if (!apply || v==sc) return sc;
    if (!visits) prior++;
    changes++;
    return v;
}

static void probe(const char *command)
{
    assert(sscanf(command,"%u%d%d%d%d",&key,&hi,&cell,&amount,&serial)==5);
    snapshot();
    printf("[");
    for (mode=1;mode<=5;mode++) {
        visits=prior=changes=observed=0;
        if (mode>1) printf(",");
        printf("[");
        show(fork_search(LIMIT,0,0,0));
        printf(",%d,%d,%d]",visits,prior,changes);
    }
    puts("]");
    mode=0;
    restore();
}
