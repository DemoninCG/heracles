/* Host only. Log the physical write, not protected move-only changes.
 * Eight native 16-bit quantities per event on the little-endian host.
 * Hash the complete chronological stream outside the instrumented binary. */
static FILE *parcel_file;
static unsigned parcel_counts[6];

static void event(unsigned kind,unsigned ply,unsigned at,unsigned score,
                  unsigned proof,unsigned extra,unsigned other)
{
    uint16_t row[8] = {kind,ply,at,at>>16,score,proof,extra,other};
    ++parcel_counts[kind];
    assert(fwrite(row,sizeof row,1,parcel_file)==1);
}

static void publish(TTEntry *e, int p)
{
    unsigned i = (unsigned)(audit_slot(e)-audit_table);
    event(2,p,i,e->score,e->context,e->move,(uint8_t)e->depth*256u+e->flags_age);
    event(3,p,e->key,0,tt_proof[p],0,0);
}

static void returned(int q,int ply,unsigned nodes,Score score,unsigned proof,int aborting)
{
    if (aborting) proof=0;  /* no consumer remains */
    if (proof) ++parcel_counts[5];
    event(q,ply,nodes,(uint16_t)score,proof,aborting,0);
}
