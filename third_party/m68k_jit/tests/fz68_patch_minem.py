#!/usr/bin/env python3
"""fz68_patch_minem.py SRC DST: writes a corrected copy of MINEM68K.c for the 68000 fuzz harness (make fuzz68-patched).

The repository's minem/src/MINEM68K.c is NOT changed. The copy differs in four places, each one a MINEM behaviour the JIT does not share
(see jit_fuzz68 notes); the harness then isolates whatever disagrees beyond them:
  1. lazy X after shifts: a later flag producer (MOVE, MOVEQ, TST, CMP, ...) overwrites LazyFlagArgDst/Src while LazyXFlagKind still holds
     a shift formula that reads those arguments. Fix: settle the pending X before any LazyFlagKind assignment.
  2. UNLK A7: MINEM stores popped+4 ("wouldn't expect this to happen"); the 68000 (and Musashi) load the popped value. Fix: popped.
  3. LINK A7: MINEM pushes the decremented SP; the 68000 (and Musashi) push the old A7. Fix: push the old value.
  4. PC width: the bridge keeps a 24-bit PC; MINEM keeps 32 bits (a popped or vector address with a garbage top byte survives in the PC
     and in the PC-relative results). Fix: mask the PC to 24 bits when it is set (m68k_setpc, Recalc_PC_Block).
Every substitution must match exactly once; otherwise the script fails (MINEM changed: the patch needs updating)."""
import sys

def sub(text, old, new, count=1):
    n = text.count(old)
    if n != count:
        sys.exit(f"fz68_patch_minem: expected {count} match(es) of {old[:60]!r}, found {n}")
    return text.replace(old, new)

def main():
    if len(sys.argv) != 3:
        sys.exit("usage: fz68_patch_minem.py SRC DST")
    with open(sys.argv[1], encoding="latin-1") as f:
        t = f.read()

    # 1. settle the pending lazy X before any flag producer changes the shared argument registers
    # right after NeedDefaultLazyXFlag, before the first producer
    anchor = "LOCALPROC NeedDefaultLazyFlagsTstL(void)"
    helper = ("LOCALPROC CM_settleX(void)   /* fz68 patch 1: the pending lazy X is computed before a producer overwrites its arguments */\n"
              "{\n"
              "\tif (kLazyFlagsDefault != V_regs.LazyXFlagKind) {\n"
              "\t\tNeedDefaultLazyXFlag();\n"
              "\t}\n"
              "}\n\n")
    t = sub(t, anchor, helper + anchor)
    import re
    t, nprod = re.subn(r"V_regs\.LazyFlagKind = (kLazyFlags[A-Za-z]+);", r"CM_settleX(); V_regs.LazyFlagKind = \1;", t)
    if nprod < 20:
        sys.exit(f"fz68_patch_minem: only {nprod} flag producers found")

    # 2. UNLK A7
    t = sub(t, "m68k_areg(7) = get_long(m68k_areg(7)) + 4;",
            "m68k_areg(7) = get_long(m68k_areg(7));   /* fz68 patch 2 */")

    # 3. LINK A7 pushes the old A7 (dstp is A7 here, already decremented)
    # (the second copy is LINK.L inside a disabled #if: patched the same way, harmless)
    t = sub(t, "m68k_areg(7) = stackp; /* only matters if dstreg == 7 + 8 */\n\tput_long(stackp, *dstp);",
            "m68k_areg(7) = stackp; /* only matters if dstreg == 7 + 8 */\n\tput_long(stackp, dstreg == 7 + 8 ? stackp + 4 : *dstp);   /* fz68 patch 3 */",
            count=2)

    # 4. 24-bit PC
    t = sub(t, "LOCALPROC my_reg_call m68k_setpc(CPTR newpc)\n{\n",
            "LOCALPROC my_reg_call m68k_setpc(CPTR newpc)\n{\n\tnewpc &= 0x00ffffffu;   /* fz68 patch 4 */\n")
    t = sub(t, "\tCPTR curpc = m68k_getpc();\n\nLabel_Retry:",
            "\tCPTR curpc = m68k_getpc() & 0x00ffffffu;   /* fz68 patch 4 */\n\nLabel_Retry:")

    with open(sys.argv[2], "w", encoding="latin-1") as f:
        f.write(t)
    print(f"fz68_patch_minem: wrote {sys.argv[2]} ({nprod} flag producers settle X)")

if __name__ == "__main__":
    main()
