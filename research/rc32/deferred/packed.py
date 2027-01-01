"""Deferred, unmeasured: pair keys touched by the same piece."""
from host import sub, block


def tables(s):
    # P, W, minor, B. Every piece can affect only one adjacent pair. The
    # original correction cells stay in their previous order in memory.
    s=block(s,"        uint16_t v[4]=", "        memcpy(&PCSQ_TBL", """        int minor=t==PT_KING || t==PT_BISHOP || t==PT_KNIGHT;
        unsigned off=t==PT_PAWN ? 0 : PC_COLOR(pc) ? 4 : 2;
        uint16_t v[4]={0,0,360+off,176+off};
        if (off==0) v[0]=k;
        else if (off==2) { v[0]=k; if (minor) v[1]=k; }
        else { if (minor) v[0]=k; v[1]=k; }
""")
    s=sub(s,"p->key[2+PC_COLOR(pc)]","p->key[PC_COLOR(pc)?3:1]")
    s=sub(s,"p->key[1]^=k;","p->key[2]^=k;")
    s=sub(s,"p->key[i]>>1","p->key[i==1?2:i==2?1:i]>>1")
    s=sub(s,"&c[1][p->key[1]","&c[1][p->key[2]")
    s=sub(s,"&c[2][p->key[2]","&c[2][p->key[1]")
    return s


def optimize_keys(s):
    s=sub(s,"Only d0 is scratch.","d0 and d2 are scratch.")
    s=block(s,".macro\tRCMOVE from,to,child",".endm",r""".macro	RCMOVE from,to,child
	move.l	RCK-S+\child(%a6),RCK+\child(%a6)
	move.l	RCK+4-S+\child(%a6),RCK+4+\child(%a6)
	move.l	16384-70(\from),%d0
	move.l	16384-6(\to),%d2
	eor.l	%d2,%d0
	.if	\child
	move.w	16384-2(\to),%d2
	.else
	move.w	16384(\to),%d2
	.endif
	eor.l	%d0,(%a6,%d2.w)
""")
    s=sub(s,"\tRCMOVE\t%a2,%a3,S", """\tmove.l\tRCK(%a6),S+RCK(%a6)
	move.l	RCK+4(%a6),S+RCK+4(%a6)
	move.l	16384-70(%a2),%d0
	eor.l	%d0,S+RCK(%a6)
	move.l	16384-6(%a3),%d0
	move.w	16384-2(%a3),%d6
	eor.l	%d0,(%a6,%d6.w)""")
    s=block(s,"\tmove.l\t16384-6(%a0),%d0\n","\tmove.w\t(%a0),%d6\n","""\tmove.l\t16384-6(%a0),%d0
	move.w	16384-2(%a0),%d2
	eor.l	%d0,(%a6,%d2.w)
""")
    s=sub(s,".irp\tk,2,4,6",".irp\tk,4,2,6")
    s=sub(s,"move.w\tRCK+2(%a6),%d0\n\tRCGRAV\t-29789","move.w\tRCK+4(%a6),%d0\n\tRCGRAV\t-29789")
    s=sub(s,"move.w\tRCK+4(%a6),%d0\n\tRCGRAV\t20165","move.w\tRCK+2(%a6),%d0\n\tRCGRAV\t20165")
    # Keep local numeric labels out of the calling macros.
    i,j=s.index("rc_read:\n"),s.index(".macro\tCORR\n")
    macro=s[i:j].replace("rc_read:"," .macro\tRCREAD").replace("\trts\n",".endm\n")
    for n in "123":
        macro=macro.replace(n+"f\n",".Lread"+n+"\\@\n").replace("\n"+n+":","\n.Lread"+n+"\\@:")
    return (s[:i]+macro+s[j:]).replace("jbsr\trc_read","RCREAD")
