# Reproducing the continuation experiment

27 December 2026 · Working checkout based on `4f792d212e14bdd734703b420164682a8594305a`, including the local `research/simple` control. Tested on Windows x86-64 with Python 3.13.3, chess 1.11.2, NumPy 2.3.2 and MinGW GCC/G++ 15.1.0. Commands below run from the repository root. Keep Python assertions enabled.

## Read the results without any engine

```sh
python -B research/continuations/analyse.py --panel --select --coverage
python -B research/continuations/answers.py
python -B research/continuations/check.py
```

[analyse.py](analyse.py) needs NumPy. [answers.py](answers.py) and [check.py](check.py) need `chess`. The data are gzip JSON Lines. No engine binaries are needed for these three commands. The following files are included so this analysis survives a build cleanup:

| File | Unit and fields |
|---|---|
| [cases](cases.jsonl.gz) | 600 turns. `id` from the reviewer's ledger, `start` FEN, `past` UCI moves and three `proposals` in order H 160k, S hybrid 160k, H 1.28M. `grades` are the original mover's expected score in 1/2000 units, using Stockfish's 600k per-move searches. |
| [results](results.jsonl.gz) | 309 turns with at least two distinct proposals. Per proposal `pilot` = reply, score for the opponent, depth, counts. `coverage` = selected defenses, zero-work slots, selected answers under those defenses, zero-work slots. `pv` = H and S lines after the proposal. `scores[4*r+a]` = H and S at zero tactical plies, then H and S at two. Defense list `r` and answer list `a` each index H, S, union, all in that order. Scores face the original mover. `cert` compares the first proposal with each distinct later one in insertion order. |
| [selection](selection.jsonl.gz) | Per proposal: 16 tie breaks × 3 ranking rules (random, distance, radius) × four allowances (1, 4, 16, 64). Values after substitution. |
| [coverage](coverage.jsonl.gz) | Per proposal and H/S/union list: number of defenses, lists with no work, partially filled lists, H and S scores after returning all answers on empty lists, then on any incomplete list. |
| [P](panel-P.jsonl.gz), [R](panel-R.jsonl.gz), [V](panel-V.jsonl.gz), [S](panel-S.jsonl.gz) | Separate UCI measurements of each candidate child. `side` is +1 for a White mover. Scores by depth contain `[White cp, depth, nodes]`; `phase` counts minors once, rooks twice and queens four times. One terminal draw needed no query. |
| [answers](answers.jsonl.gz) | 196 lines from 98 strict reversals. `delta` = original grade difference favoring that model's choice (1/2000). `line` begins with the defense, then the answer. `rival` = Reckless proposal. P and V contain the original answer then the rival, each `[mover cp, depth, nodes]`. |

The [first plan](plan.md) preceded the comparisons. The [panel](referees.md), [selection](selection.md) and [answer](answers.md) studies were additions in that order. The matched-depth blend, dropping the five largest contributions and the defense coverage check were added after examining initial results. Reported intervals use the normal approximation, summing centered paired effects within opening before computing the variance. They are descriptive, with no adjustment for multiple comparisons. The same games can appear in several analyses.

## Recreate the finite games

Use the [Stockfish 19 source tag](https://github.com/official-stockfish/Stockfish/tree/sf_19) and [nn-1a298aa575a0.nnue](https://tests.stockfishchess.org/api/nn/nn-1a298aa575a0.nnue). Set `SF19_SRC` to the directory containing Stockfish's `position.cpp`, and `SF19_NET` to the network file. Defaults use the earlier local `heracles/build/ceiling/dl/` checkout. The builder checks the network SHA-256 and compiles the **unmodified source** for an AVX2 host. Use a clean `research/continuations/build/` when changing compiler flags or sources.

```sh
python -B research/continuations/build.py
python -B research/continuations/study.py --out research/continuations/build/base.gz
python -B research/continuations/study.py --select --out research/continuations/build/selected.gz
python -B research/continuations/study.py --coverage --out research/continuations/build/coverage.gz
python -B research/continuations/check.py --observe
```

[build.py](build.py) generates two files in the ignored build folder from [Simple](../simple/README.md). It inserts a switch at the neural call and an observer at `try_move` that counts search entries spent under a successfully made move, including scouts, re-searches and partial iterations. Replies and answers use the same tie break, ascending encoded Heracles move. [teacher.cpp](teacher.cpp) restores positions with the public Stockfish API and calls its evaluator with zero optimism. [observe.c](observe.c) expands the full game and computes both horizons and all 16 list combinations from new static calls. The pilots see normal caches. Outside the pilots there are no cache hits, null moves or speculative cutoffs. Shared special endings and draws cost zero teacher calls. The program asserts on exceeding the supported history or check-chain limit.

The first run took about 100 seconds on three workers. [selection.inc](selection.inc) initializes a xorshift32 stream from the proposal child's lower 32-bit board key (fallback 20261227), then uses a Fisher–Yates shuffle for each repetition. All three rules share each permutation. Both follow-up modes recompute the entire base game and assert equality with the archived results. Compare replays by decompressed bytes. [study.py](study.py) prints the uncompressed SHA-256:

| Archive | SHA-256 of decompressed bytes |
|---|---|
| cases | `6996cf453b6e1b7a4f62fd3922a5a79d2455dc07807a534a8b18754d109b1df4` |
| results | `668cae20342f58152ce1aead12b2950fa7697754e7ebbd3498245228a6513fe9` |
| selection | `452cd9e83a108be15355b1f19c073453383f1ceb9f3206930db3764390c17944` |
| coverage | `e2f51d305f3925ad7c8dd17ec6e1ce9d9745acf4d07b8ef3a66f6f9c27e83e28` |

`check.py` tests the cost and probability recurrences and path-radius formula by exhaustive enumeration on 128 small games. It validates archived legal lines and monotonicity under enlarging each move set. `--observe` compares 960 H and raw S scores with the [previous CSV](../evaluation/disagreements.csv), replays all legal branches for cases 443 and 461 in python-chess, independently reconstructs and applies the minimum interventions, and checks the quiet king escape. `--pilots` additionally needs the existing Simple executable and the reviewer's `work/bin/herlab.exe`; all 677 nonterminal pilot submissions and counts matched for each evaluator. These optional binary checks and re-extraction of the original 600 turns require local assets. The archived cases suffice to rebuild the new experiments.

## Recreate the external grades

The [panel runner](panel.py) pins Windows release binaries by SHA-256. Place [Patricia 5.1 v3](https://github.com/Adam-Kulju/Patricia/releases/tag/5.1), [Reckless 0.9.0 AVX2](https://github.com/codedeliveryservice/Reckless/releases/tag/v0.9.0), [Viridithas 20 v3](https://github.com/cosmobobak/viridithas/releases/tag/v20.0.0) and [Stockfish 19 universal](https://github.com/official-stockfish/Stockfish/releases/tag/sf_19) at `PANEL_P`, `PANEL_R`, `PANEL_V`, `PANEL_S` respectively (environment variables containing full executable paths). The defaults use the ignored local builds. The Python scripts never download or install engines. The panel writes to a separate replay folder and can resume a partial file. Use a fresh folder if conditions change.

```sh
python -B research/continuations/panel.py --out-dir research/continuations/build/replay
python -B research/continuations/answers.py --run --file research/continuations/build/replay/answers.gz
python -B research/continuations/answers.py --example
```

One thread per process, 16 MiB hash, new UCI game for every search, history supplied from the stored start. No opening book or external endgame tables. The spot check on 461 uses depth 16. The main panel used depth because an exploratory nodes-only Patricia command failed to return normally. All 683 nonterminal candidate children reached the specified depths with every program, and all challenged answer searches reached depth 14. A depth, a count or a centipawn need not mean the same thing across implementations.
