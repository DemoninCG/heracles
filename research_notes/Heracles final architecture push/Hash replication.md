# Heracles 3.2 — position hash replication

## Does the committed release return another position’s score?

### Takeaway

**Yes, independently in both caches.** In release C, B inherits A’s static **366** instead of **130**. With the eval cache cleared before *every* quiescence call, B inherits A’s **290** instead of **130**. [Clean probe](#clean-probe)

### Cited Findings

- Both positions have key `1b327239:68e3`. A is in check (Rb5 attacks Kb7); B is not. Neither side that just moved is in check. There are 5 and 21 legal replies respectively. These are valid chess diagrams; `0 1` is placeholder history, as in the release exporter. [Probe](#clean-probe) · [board.c:337–346,404–407; movegen.c:561–575](#release-sources)
- Ordinary search skips static eval in check, but qsearch probes TT **before** evasions. The probe lets A naturally store an exact result and verifies B finds it. Adding a white pawn on b6 to **both** diagrams blocks the check and preserves equality by XOR: `188438c1:b6ef`, 23/21 replies, eval **735, 735, −139**. [Probe](#clean-probe) · [search.c:286–315,408–415,501–518](#release-sources)

#### Clean probe

Run from repository root in Bash. Each triple is A cold, B warm, B cold. One host build, unedited sources; `cold()` only clears eval. Original archive directory: `/tmp/opencode/hera-verify-hash`; use a fresh directory for repeats.

```bash
(
set -eo pipefail
d=$(mktemp -d)
git archive be3baf4 heracles/engine | tar -x -C "$d"
cd "$d/heracles/engine"
gcc -std=c99 -O2 -fno-strict-aliasing -x c -o probe - <<'C'
#include <assert.h>
#include <stdio.h>
#include "engine_unity.c"
void load(Board *b, const char *s) {
    HMove m[MAX_MOVES];
    assert(board_set_fen(b,s) && !in_check(b,b->side^1));
    int n=movegen_legal(b,m);
    printf("%08x:%04x check=%d legal=%d\n",(unsigned)b->hash,
           (unsigned)b->hash_hi,in_check(b,b->side),n);
}
void cold(void) { memset(g_eval_tt,0,sizeof g_eval_tt); }
int q(Board *b) {
    cold();
    return qsearch(b,-SCORE_INF,SCORE_INF,0,in_check(b,b->side));
}
int main(int n, char **v) {
    Board a,b;
    load(&a,v[1]); load(&b,v[2]);
    int x=eval_position(&a); int y=eval_position(&b);
    cold(); printf("eval %d %d %d\n",x,y,eval_position(&b));
    if (n>3) {
        assert(tt_init(2u<<20));
        x=q(&a);
        TTEntry *t=tt_probe(b.hash,b.hash_hi);
        assert(t && TT_FLAG(t)==TT_EXACT);
        y=q(&b);
        tt_clear(); printf("q %d %d %d\n",x,y,q(&b));
    }
}
C
./probe '8/1K6/2Pp4/1r6/8/5R2/4P1k1/8 w - - 0 1' '1R6/8/K2p4/1p5r/4k3/8/6P1/8 b - - 0 1' q
./probe '8/1K6/1PPp4/1r6/8/5R2/4P1k1/8 w - - 0 1' '1R6/8/KP1p4/1p5r/4k3/8/6P1/8 b - - 0 1'
)
```

#### Release sources

All line references use `be3baf421f195e95f06735389a8c5ca48971d24e`. Read with `git show be3baf4:heracles/engine/eval.c | nl -ba` from the repo root; substitute the named file, replacing `engine/` for `mac/` or `tuner/` references.

### Inferences

The b6 example is a correlated witness, not a second independent event. Opposite sides to move exclude this pair from an actual same-side repetition scan. [board.c:1034–1052](#release-sources)

### Gaps

No retrograde proof, game trials, Mac timing, or replication of earlier trace frequencies.

## Where does rank matter?

### Takeaway

The nominal 48-bit feature table has **rank 32**. Independent high words alone buy **zero extra eval bits** and **one TT bit at 2 MiB**. [Derivation below](#rank-calculation)

### Cited Findings

#### Rank calculation

- For each feature, consecutive draws give `(x, low16(T(x)))`, where T is unsigned xorshift32 `<<13, >>17, <<5`. GF(2) linearity carries through XOR: `T(1b327239)=fbda68e3`. XOR elimination on the 32 white-pawn lows a2–h5 alone gives 32 pivots (draws 145,147,…,207). [board.c:60–69,139–159,206–207,243–274; types.h:21–26](#release-sources)
- Fix the low 16 index bits. For hash difference `u<<16`, let `v=low16(u XOR (u<<13))>>1`. Tag difference is `low16(v XOR (v<<5))`. Zero requires `u=0` or `0x2001`; one requires `v=0x8421`, impossible for 15-bit v. **Thus `|1` merges no additional release keys**: raw and forced tags both give rank 31, kernel `0x20010000`. Both examples have phase 4, routed to C on Mac; assembly uses the same mask above phase 6. [board.c:29,208; eval.c:22–31,321–341; mac/m68k_hot.S:1348–1365](#release-sources)
- A 2 MiB TT has 2 ways × 8 bytes per set. Index bit 16 separates that kernel: rank 32, so **every matching occupied TT entry already implies equal full release keys**. At 1 MiB rank is 31; at 512 KiB or below the tag supplies all 16 conditional bits (freeing input bit 15 restores the missing dimension). [tt.h:13–23; tt.c:15–34,90–127; mac/main_mac.c:711–737](#release-sources)

### Inferences

Under uniform unrelated probes, two occupied 2 MiB ways give roughly `2/32768` matches, versus `2/65536` with independent highs. Eval stays `1/32768` per occupied slot. New short-tag matches can have different lows. Verifying **all 48 bits** on probe and same-key store gives `2/2^31` TT and `1/2^32` eval, conditional on index. For this **already equal-low** pair even full verification leaves `1/65536` over random high tables.

### Gaps

These are model probabilities, not measured search errors or strength effects.

## What follows for planning?

### Takeaway

Separate the high feature stream at initialization. Rehashing the final low cannot split A/B. [board.c:139–159](#release-sources)

### Cited Findings

- Repetition compares both words, so gains the full 16 bits under independence. Clock and reversible history remain outside the key; different search bounds on the same board can be path-dependent. [board.c:284–294,1034–1052; search.c:465–497,903–908](#release-sources)
- Book lookup checks low32, a redundant low nibble of T(low), and move legality. Generation takes `bookhash`, deduplicates by low/nibble/move and sorts; Rice deltas encode **only** sorted lows. [book.c:49–82,133–193; uci.c:158–180; tuner/build_book.py:359–394,421–426; tuner/compress_book.py:95–125](#release-sources)

### Inferences

Keep both RNG advances per feature, including unused rows, side, rights and EP. A different seed at identical xorshift stride is still linear: the basis above expresses any seed as XOR of shifted states. Prefer nonlinear per-feature generation. With independent highs, reserve raw tag zero as always-miss (`BEQ` after `MOVE.W` instead of `OR #1`, equivalent C check): nearly 16 eval bits, same entry size. For legacy book data the redundant nibble can simply be ignored. Genuine 36-bit generation needs original positions; reuse compressed deltas only if ordered lows including multiplicities match.

### Gaps

No mitigation implemented, book regenerated, or collision rate measured.
