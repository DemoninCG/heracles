# Move quality

Heracles is given positions from real games. Stockfish judges its move and the one played, and the average loss is compared with that of rated players in the same positions.

    python quick.py rate NAME DISK        # a new version: 10,000 positions, about half an hour at 3.6's speed, +-20 points
    python kaufman_check.py               # the same data without draws, with close opponents, wins and losses balanced

**The raw number is not a FIDE rating.** 3.3 reads 2306 and 3.6 reads 2642, against 2366 and 2626 today by all routes together. Between them, use

    FIDE today = 2366 + 0.77 x (raw - 2306)

Differences between versions on the raw scale need no correction for bias, but shrink by the same 0.77. Do not extend the line far beyond 3.6.

| File | Contents |
|---|---|
| `positions.jsonl` | 42,158 positions with the players' ratings, moves and results: present day, 1993-2003, and 17 old machines |
| `moves.jsonl` | the moves of 3.3 and 3.6 at 40/2 speed |
| `judge.jsonl`, `judge_sf10.jsonl` | values from Stockfish 19 and Stockfish 10 |
| the same with `_86` | 9,893 positions from 1985-87 (`sample86.py`), for the 1986 scale (`era86.py`) |
| `baseline.jsonl`, `baseline.json` | what `quick.py` needs for a new version |

Stockfish 19 is the main judge. Stockfish 10 rates both versions 60 to 80 higher, which is counted as uncertainty. On 13 old machines of known rating the measure is right on average (+5 and +26 for the two judges, 1993-2003 players), with about 100 points of error for a single machine.
