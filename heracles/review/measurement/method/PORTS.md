# Switchboard ports (method/m1 worktree, `HERACLES_SWITCHBOARD` builds only)

The switchboard is the tuning branch's engine (`tune/x01`, 5eca709). It is
built with `-DHERACLES_TUNE -DHERACLES_SWITCHBOARD` (`make heracles_switch`)
and adds:
* runtime switches (`setoption name SW_<NAME> value 0|1`);
* `setoption name HeadFile value PATH|default`;
* `swinfo`, which reports the switches, the head checksum and the tune values;
* a full per-game reset on `ucinewgame`.

Every build without the flag is byte-identical to the tuning branch. The
patches are [switchboard.patch](switchboard.patch) for the F1 binary
(`1dd8cffa…`) and [switchboard-f2.patch](switchboard-f2.patch) for the F2,
C and P1 binary (`d2a93a8a…`). Both are against `tune/x01` and uncommitted on
branch `method/m1`.

## F1 switches: the tuning agent's re-checks, made runtime

| Switch | Bit | Source | Gate |
|---|---:|---|---|
| SW_SPC | 0x001 | `RC_SPC` (tune/x01) | G1: identical to the `-DRC_SPC` build |
| SW_LMRDS | 0x002 | `RC_LMRDS` | G1 |
| SW_ALPHARED1 | 0x004 | `RC_ALPHARED1` | G1 |
| SW_DRAW | 0x008 | `RC_DRAW` | G1 |

## F2 switches: ports of review/search-ideas (fcc35c7) `EXP_*`

The originals ran on an older engine, so there is no exact reference. Each
port copies the original's conditions and arithmetic. The table lists where
each one acts in X01's `ab_entry` / `q_entry`.

| Switch | Bit | Original | What the port does |
|---|---:|---|---|
| SW_QSMC | 0x010 | `EXP_QSMC` | In qsearch (not in check), after two moves, counting a searched TT move, only recaptures on the previous destination and checks are searched. Q nodes record their move (and piece) when QSMC or CORR is on. |
| SW_CORR | 0x020 | `EXP_CORR` | Pawn + continuation correction history: corrections of ±1024/16 cp added to the static eval and to qsearch stand-pat, after R50. Learned at TT store from non-tactical results that bound the raw eval, bonus (best − raw)·depth/8 clamped to ±256, gravity >> 10. |
| SW_CONTH | 0x040 | `EXP_CONTH` | Two-ply continuation history (2 × 32K hashed int16). It is folded into the quiet value as (2·history + cont1 + cont2)/4, which orders quiets and feeds history pruning and LMR through `m_hist`. Updated with ± the history bonus on quiet cutoffs. |
| SW_SE | 0x080 | `EXP_SE` | Singular extensions, as described below. |
| SW_R50 | 0x100 | `EXP_R50` | Static eval and stand-pat scaled by (200 − min(halfmove, 100))/200 through a 1/256 table, for halfmove ≥ 4. |
| SW_HIND | 0x200 | `EXP_HIND` | At non-PV, not-in-check nodes with both static evals known: depth +1 if the parent reduced by ≥ 3 and the eval sum ≤ 0; depth −1 if reduced by ≥ 1, depth ≥ 2 and the sum > 100. Reductions are recorded per ply, 0 for the first move, null move and re-searches. |
| SW_THREAT | 0x400 | `EXP_THREAT` | Quiet value +4000 if a knight, bishop, rook or queen leaves a square attacked by an enemy pawn, −4000 if it moves onto one, clamped to ±16000. |

**SE in detail:**
* **Trigger:** non-root, depth ≥ 6, and a TT move with a lower or exact bound
  at depth ≥ depth − 3, inside twice the root depth.
* **Singularity test:** a null-window search at (depth − 1)/2, without null
  move, below sbeta = ttScore − 2·depth, with the TT move excluded.
* **Outcomes:**
  * the TT move is extended by +2 (non-PV, more than 20 below sbeta) or +1;
  * multi-cut: return sbeta if sbeta ≥ beta;
  * otherwise −2 if ttScore ≥ beta.
* **Excluded searches skip:**
  * the TT move and TT cutoffs;
  * node pruning;
  * IIR;
  * HIND;
  * TT stores and CORR learning.

  They return alpha when no other move exists.

**What 3.2 had dropped:**
* **Pawn hash.** The originals indexed CORR's pawn table with an incremental
  pawn hash. 3.2 dropped it, so the port builds a pawn-structure key per call
  from the pawn lists (xorshift Zobrist values). The behaviour is equivalent;
  the host speed is irrelevant.
* **Piece stack.** 3.2 also dropped the piece stack. The port records the
  piece on each ply's destination square in switchboard-only state.

**Combination rule, new in the switchboard:**
* SPC never fires inside an SE excluded search. The originals were always
  built one at a time, so they never met.
* There, ProbCut would cut on the TT bound of the very move being excluded.
* This changes nothing when SE is off, so G1's SPC gate still holds.

**Fixed feature sets (added for 3.3).**
* `-DHERACLES_FEATURES=mask` compiles the same feature code with constant
  switches, for host and Mac. That defines `HERACLES_SB` in `search.h`;
  runtime switches and a fixed set are mutually exclusive.
* `-DHERACLES_V33` (in `engine/version.h`) selects the K90T8 head
  (`nnue_data_v33.h`) and `RC_ALPHARED1`, with no switch code. That is
  Heracles 3.3; see [v33/README.md](v33/README.md).
* **Changes that keep the same values:**
  * CORR's pawn key is kept per ply with `sb_pawn_key_after()` (an XOR over
    moved, promoted and captured pawns) instead of a rescan per read.
    `-DSB_CHECK_PKEY` aborts on any difference.
  * CONTH's two previous-move keys are computed once per scoring call and
    per cutoff.
  * `search_go` initialises the key table, so a missing `ucinewgame` no
    longer leaves CORR's pawn keys at zero. Every game in F1, F2 and C sent
    `ucinewgame`.

**Gates.** [gates_f2.py](gates_f2.py) checks:
* builds without the flag are identical to the tuning branch;
* each new switch changes the search and plays only legal moves;
* all eleven together play legal moves;
* games repeat exactly after `ucinewgame`.

[gates.py](gates.py) (G0–G4) is rerun on the same binary.
