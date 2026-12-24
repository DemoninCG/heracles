/* Search constants shared by search.c and mac/core68k.S (plain numbers only). */
#ifndef HERACLES_TUNE_H
#define HERACLES_TUNE_H
#define T_RFP     99    /* reverse futility and R1: margin per ply */
#define T_RFPI    45    /* reverse futility: less when improving */
#define T_NMPG    20    /* null move: evaluation above beta by this much */
#define T_NMPX    5     /* null move: (eval - beta) * this / 1024 more plies, up to 3 */
#define T_HPRUNE  1107  /* history pruning: limit per ply */
#define T_SEEQ    36    /* quiet moves may lose this much per ply */
#define T_SEEC    87    /* deferred captures likewise */
#define T_LMRB    145   /* reductions: base / 256 */
#define T_LMRD    659   /* divisor */
#define T_LMRH    10    /* history * this / 16384 fewer plies: 8, 10 or 12 */
#define T_HBM     27    /* history bonus: this * depth^2 ... */
#define T_HBX     1459  /* ... up to this */
#define T_CONTB   7     /* continuation bonus, quarters of the history bonus */
#define T_MALUS   5     /* malus of the quiet moves tried before, likewise */
#define T_AGE     3     /* history kept from the last search, eighths */
#define T_ASP     9     /* first aspiration half-window */
#define T_QDELTA  240   /* quiescence: delta margin */
#define T_QLZ     560   /* quiescence: material alone decides this far outside */
#define T_CORRG   16    /* evaluation correction, 256ths of the cell sum */
#define T_PCM     2     /* a node that fails low from depth 2 on credits the quiet move that led to it: halves of the history bonus, 0 = off */
/* Fixed piece values in the evaluation. */
#define T_MP      94
#define T_MN      338
#define T_MB      353
#define T_MR      518
#define T_MQ      981
/* Thinking time, 128ths of the soft limit (T_TTR2: weight of the change since the last move). */
#define T_TFL     173   /* after a fail-low or a drop of the score */
#define T_TDOM    82    /* when one move has most of the nodes */
#define T_TCUT    92    /* no new iteration after this share */
#define T_TTR2    51
#define T_QMARGIN 31    /* quiescence: parent margin, also R1 at depth 0 */
/* Move-count limits by depth 0-4: not improving, improving. */
#define T_LMPN0   2
#define T_LMPN1   3
#define T_LMPN2   3
#define T_LMPN3   5
#define T_LMPN4   8
#define T_LMPI0   3
#define T_LMPI1   4
#define T_LMPI2   8
#define T_LMPI3   13
#define T_LMPI4   19
#endif
