"""N: join ordinary final direct updates to the *existing* D32 reader."""
from itertools import product
from flow import Contract, cheapest, cost, render
from lab_next import OUT, WIDE, TICK, edit, init, load, save, screen
from streams import Region, Streams, back_edge


def schedule(width, batch, unroll, movem):
    """Allocate a batch, then let the reader destroy each stored register.

    D4/D5 are constants, D6 loop count, D7 side. Six live streams plus
    the row directory use all seven address registers. No spill slots.
    """
    n = width//2
    assert n % unroll == unroll % batch == 0 and batch <= 4
    assert not movem or batch > 1
    program = []
    wires = {}
    handoffs = []
    for r in range(batch):
        # Pending lanes and the four fixed registers must survive. The
        # reader is alpha-renamed; its only data scratch is the result.
        t = Contract(4, 8, r, r, "N", protected=tuple(i for i in range(8) if i != r))
        fragment = cheapest(t)
        handoffs.append(fragment)
        wires[r] = [render(ins, 4) for ins in fragment]
    for start in range(0, unroll, batch):
        if movem:
            program.append(f"movem.l (%a0)+,%d0-%d{batch-1}")
        for r in range(batch):
            if not movem:
                program.append(f"move.l (%a0)+,%d{r}")
            program.extend([f"sub.l (%a2)+,%d{r}", f"add.l (%a6)+,%d{r}"])
            program.extend(wires[r])
            program.append([start+r, r])  # opaque reader, now without its load

    # Prove the address balance at *each* back edge and on exit; an
    # updated lane must still be the same lane when it reaches the LUT.
    for view in (0, 1):
        off = view*n*4
        s = Streams(n, prev=Region("stack", off, n*4, 4),
                    saved=Region("stack", 4*width+16+off, n*4, 4, True),
                    old=Region("rows", 0, n*4, 4), new=Region("rows", 0, n*4, 4),
                    lut=Region("lut", view*n*512, n*512, 512))
        for i in range(0, n, batch):
            live = dict(enumerate(s.consume("prev", batch)))
            for r in range(batch):
                lane = (live.pop(r),)
                assert lane == s.consume("old") == s.consume("new")
                assert lane == s.consume("saved", write=True) == s.consume("lut")
            assert not live
            s.edge(i+batch)

    loads = (12+8*batch if movem else 12*batch)
    stores = sum(cost(p)[0] for p in handoffs)
    # Per two views. The adds, subs, table accesses and readout branches
    # are identical and cancel. The only spill traffic is at function entry.
    inner = (loads+stores)*width//batch+2*back_edge(n//unroll)
    size = (4 if movem else 2*batch) + 4*batch + sum(cost(p)[1]+68 for p in handoffs)
    return dict(unroll=unroll, batch=batch, movem=movem, body_bytes=size*unroll//batch,
                inner=inner, program=program)


def nominate(census):
    visits = census["budget"]["counts"]
    width = 112
    # All MOVEM loads + stores with d16 except the very first store.
    original = (76+76)*(width//8)-4 + 12*width + 2*back_edge(width//8)
    # Path differences in 68000 clocks. Original: remove the apply and
    # read calls; fused: two BSRs, pass rows, reverse LUT views if black.
    # Cancel identical phase selection, side test at return, row setup,
    # metadata propagation, constants, and the update's MOVEM save/restore.
    before = dict(apply_call=12+16+20+8+10, load_args=32, capture_test=12+12,
                  push_head=12+26+8+24+20+8, read_frame=48+64+52+16,
                  outer=4+2*6+back_edge(2), read_result=4)
    after = dict(call=24+20+8, load_args=16+16+8, head=4+18, read_result=4,
                 views=2*(18+16), side=12+4)
    gate = 22*visits["capture"] + 56*visits["promotion"] + 54*visits["eligible"]
    reverse = visits["white"]*22 + (visits["eligible"]-visits["white"])*(16+8+16+8)
    choices = []
    for batch, unroll, bulk in product((1, 2, 4), (1, 2, 4, 8), (False, True)):
        if unroll % batch or (batch == 1 and bulk) or (batch > 1 and not bulk):
            continue  # scalar loads are the batch-one schedule
        trial = schedule(width, batch, unroll, bulk)
        saving = original-trial["inner"]+sum(before.values())-sum(after.values())
        saved = saving*visits["eligible"]-reverse-gate
        trial.update(clocks=saved, pct=round(100*saved/(census["base"]["ticks"]*TICK), 6))
        choices.append(trial)
    best = min((p for p in choices if p["body_bytes"] <= 680),
               key=lambda p: (-p["clocks"], p["body_bytes"]))
    return dict(before=before, after=after, gate=gate, side=reverse, original=original,
                menu=choices, choice=choices.index(best))


def routine(src, trial):
    path = src/"mac/m68k_hot.S"
    s = path.read_text()
    # Keep the trained pairing and every D32 reader path. Rename its three
    # physical operands simultaneously to avoid overlapping substitutions.
    block = s[s.index(".Lj0_in:"):s.index(".Lj1_in:")]
    first = "\tmove.l (%a0)+,%d0\n"
    assert block.count(first) == 1 and first+"\tbpl.s" in block
    tail = block.replace(first, "").replace("%d4", "%d5").replace("%d3", "%d4")
    body = []
    for line in trial["program"]:
        if isinstance(line, str):
            body.append("\t"+line+"\n")
        else:
            i, r = line
            body.append(tail.replace(".Lj0_", f".Ljoined{i}_").replace("%d0", f"%d{r}"))
    header = s[s.index(".ev_synced:\n")+len(".ev_synced:\n"):s.index("\tmove.l\t%d1, -(%sp)\t\t| bias")]
    header = header.replace(".ev_", ".Lj_")
    # Board in A2, current accumulator in A4. Process white first so
    # prev/dst advance monotonically even when the mover is black.
    return f"""
	.globl	n1_sync
	.type	n1_sync, @function
n1_sync:
	movem.l %d2-%d7/%a2-%a6,-(%sp)
	move.l 48(%sp),%a2
	move.l 52(%sp),%a4
{header}	move.l %d1,%a3
	add.w %d0,%d0
	lea g_nnue_lut_bkt,%a1
	move.l (%a1,%d0.w),%a1
	lea -ACC_SIZE(%a4),%a0
	move.w ACC_WXOR_OFF(%a0),ACC_WXOR_OFF(%a4)
	clr.w ACC_DW_OFF(%a4)
	move.b 436(%a2),%d7
	beq.s .Lj_white
	lea (NNUE_H2*512)(%a1),%a1
.Lj_white:
	move.w #508,%d4
	move.w #512,%d5
	lea edge_direct,%a5
	moveq #0,%d1
	move.b ACC_WXOR_OFF(%a4),%d1
	move.w ACC_MVPC_OFF(%a4),%d0
	move.w ACC_MVPR_OFF(%a4),%d2
	bsr.w .Lj_view
	tst.b %d7
	beq.s .Lj_black
	suba.l #NNUE_H*512,%a1
.Lj_black:
	move.w #0x0800,%d1
	move.b (ACC_BXOR_OFF-ACC_B0)(%a4),%d1
	move.w (ACC_MVPC_OFF-ACC_B0)(%a4),%d0
	move.w (ACC_MVPR_OFF-ACC_B0)(%a4),%d2
	bsr.w .Lj_view
	move.l %a3,%d0
	movem.l (%sp)+,%d2-%d7/%a2-%a6
	rts
.Lj_view:
	eor.w %d1,%d0
	add.w %d0,%d0
	add.w %d0,%d0
	move.l (%a5,%d0.w),%a2
	eor.w %d1,%d2
	add.w %d2,%d2
	add.w %d2,%d2
	move.l (%a5,%d2.w),%a6
	moveq #(NNUE_H2/{trial['unroll']}-1),%d6
.Lj_batch:
{''.join(body)}	dbra %d6,.Lj_batch
	rts
	.size n1_sync,.-n1_sync
"""


def install(src, trial):
    path = src/"mac/m68k_hot.S"
    body = routine(src, trial)
    site = "\tmove.l\t%a3, -(%sp)\n\tpea\t-ACC_SIZE(%a3)"
    edit(path, site, """	tst.b ACC_CAPPC_OFF(%a3)
	bne.s .Lj_old
	move.b ACC_MVPC_OFF(%a3),%d0
	cmp.b ACC_MVPR_OFF(%a3),%d0
	beq.w .Lj_call
.Lj_old:
"""+site)
    end = "\t.size\teval_position, .-eval_position"
    edit(path, end, """.Lj_call:
	move.l %a3,-(%sp)
	move.l %a2,-(%sp)
	jsr n1_sync
	addq.l #8,%sp
	asr.l #4,%d0
	tst.b 436(%a2)
	beq.s .Lj_plus
	sub.w 448(%a2),%d0
	bra.s .ev_store
.Lj_plus:
	add.w 448(%a2),%d0
	bra.s .ev_store
"""+end+"\n"+body)


if __name__ == "__main__":
    init()
    data = nominate(load(OUT/"census.json")[WIDE])
    save(OUT/"blocks.json", data)
    print([{k: v for k, v in t.items() if k != "program"} for t in data["menu"]], flush=True)
    winner = data["menu"][data["choice"]]
    assert winner["pct"] >= .2
    for arm, t in (("scalar", schedule(112, 1, 4, False)), ("batch", winner)):
        screen(WIDE, arm, lambda src: install(src, t))
