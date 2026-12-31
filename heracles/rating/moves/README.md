# Move quality

Heracles is given positions from real games. Stockfish judges its move and the one played, and the average loss is compared with that of rated players in the same positions.

    python quick.py rate NAME DISK        # a new version: 10,000 positions, about half an hour at 3.6's speed, +-20 points
    python kaufman_check.py               # the same data without draws, with close opponents, wins and losses balanced

**The raw number is not a FIDE rating.** 3.3 reads 2307 and 3.6 reads 2643, against 2377 and 2646 today by all routes together. Between them, use

    FIDE today = 2377 + 0.80 x (raw - 2307)

Differences between versions on the raw scale need no correction for bias, but shrink by the same 0.80. Five other CCRL engines (2227 to 2951) follow the same line within about 35 points on the FIDE scale (`../RATINGS_AND_SCALES.md`, section 5).

| File | Contents |
|---|---|
| `positions.jsonl` | 42,158 positions with the players' ratings, moves and results: present day, 1993-2003, and 17 old machines |
| `moves.jsonl` | the moves of 3.3 and 3.6 at 40/2 speed |
| `judge.jsonl`, `judge_sf10.jsonl` | values from Stockfish 19 and Stockfish 10 |
| the same with `_86` | 9,893 positions from 1985-87 (`sample86.py`), for the 1986 scale (`era86.py`) |
| `baseline.jsonl`, `baseline.json` | what `quick.py` needs for a new version |
| `ccrl_moves.jsonl`, `ccrl_values.jsonl` | the moves of five CCRL engines in the first 3,000 positions of `baseline.jsonl` (`play_ccrl.py`) and their values |
| `ccrl_line.py`, `ccrl_line.json` | those engines on the raw scale, by both judges |
| `ccrl_deep/` | 1,500 of the positions marked again with five times the search (`compare.py`) |

Stockfish 19 is the judge. Stockfish 10 is kept as a check: it rates Heracles 60 to 100 higher and other engines 80 to 360 higher, scatters them twice as far from their CCRL order, and moves towards Stockfish 19 when it searches longer. On 13 old machines of known rating the measure is right on average (+5 and +26 for the two judges, 1993-2003 players), with about 100 points of error for a single machine.
