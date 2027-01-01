# Heracles 3.6 Simple

**How much work does your idea need to play as well as 3.6?** Try it before investing in assembly or even a fast implementation. Each player gets a fixed allowance per move. Taking longer on the host only makes the match take longer.

Simple is a separate C implementation of the 3.6 decision rules. It runs on Windows and Linux. You can use it as an opponent from any language, or copy the code to start an experiment.

## Play a first match

From the repository root, with GCC, GNU Make and Python 3, try the release against Simple:

```powershell
make simple engine
python -m pip install chess
python heracles/match/node_match.py heracles/engine/heracles_uci.exe --nodes 2048 --max-pairs 6 --workers 2 --fresh-games --results research/simple/build/first.json
```

On Linux use `python3` and omit `.exe`. With the two controls, look for identical move lists when the colors reverse. To test your own UCI player, substitute its path for `heracles/engine/heracles_uci.exe`. Only `make simple` is needed to build the opponent.

The [match runner](../../heracles/match/node_match.py) uses `research/simple/build/simple.exe` (Linux: `simple`) as the default opponent. A second executable overrides it. Each opening is played twice, once with each player to move first. `--fresh-games` starts clean processes every game. The JSON records the budgets, starting FENs, both move lists, scores from the candidate's perspective and termination reasons. Inspect illegal moves and draws at the 400-ply cap before interpreting a score.

Six pairs are a smoke test. For evidence, use many independent starts (`--openings file.fen`, one FEN per line), keep a separate set for confirmation and measure uncertainty over **pairs**. With identical play, every pair scores 1–1 even if every game is decisive. A zero-width interval in such a sample says little about future games.

## Decide what counts

* **Same work unit:** `--nodes 2048` gives both players 2,048 counts per move. Simple charges one for each main search entry and one for each quiescence entry, including both at the transition. As in 3.6, the stop check runs every 64 counts. Use multiples of 64. A forced move, terminal position, mate or depth limit can finish early.
* **Different work units:** suppose a prototype examines sets of positions. Give it a budget of 512 set operations with `--nodes 512 --nodes-b 2048`. Repeat at 256 and 1,024 while holding Simple fixed. If it draws level at 512, the question for the Plus is whether one set operation can cost at most four average 3.6 counts, including setup and bookkeeping. The match alone cannot establish that cost.
* **Hardware claim:** check memory and disk use, then compare under [equal emulated Mac time](../../heracles/review/measurement/v35/speed/final33/plan.md) against the shipped player. Simple's host speed and memory layout have no role in that comparison.

## Change the player

Keep this directory as the control. To branch from it, copy its source files and Makefile to a sibling such as `research/idea/`, omit `build/`, and run `make -C research/idea`. Pass the resulting `research/idea/build/simple.exe` as the candidate. Keep the [shared engine files](../../heracles/engine/) unchanged so the control stays fixed.

| Starting point | What it does |
|---|---|
| [player.h](player.h) | `new_game` resets state; `choose_move` returns a move under the given limits. Replace the search entirely here by implementing these functions in your own source and updating `PLAYER` in the [Makefile](Makefile). |
| [search.c](search.c) | Start at `choose_move` and follow `search`, `children`, `try_move`. `exhausted` defines the work unit. No clock, book, pondering or 68000 code. |
| [history.c](history.c) | Move ordering, cutoff rewards and learned corrections. The pawn key is rebuilt from the board. |
| [evaluation.c](evaluation.c) | Recomputes both 112-neuron perspectives from the board on a cache miss. Uses the trained 3.6 weights and evaluates each output curve directly. |
| [uci.c](uci.c) | Synchronous `uci`, `isready`, `ucinewgame`, `position startpos` or `position fen …` with optional `moves`, `go nodes N`, `go depth D`, `eval`, `quit`. |

The board, move generators, exchange test, endgame rules, weight decoder and transposition table come from the release sources. The 1 MiB transposition table, 512 KiB evaluation cache, history collisions and move ordering affect decisions. Simple keeps those behaviors. `ucinewgame` clears both caches and history; the release UCI executable retains its evaluation cache, hence the fresh processes above.

## Verify the control

`make check-simple` needs only the compiler, Make and Python's standard library. It runs [11,972 recorded searches](../../heracles/review/measurement/v35/speed/results/) through UCI and compares every iteration's depth, move, score and count plus the final submission. `--trace` writes the raw records to standard error. The last iteration reported to UCI can disagree with `bestmove`: 3.6 can adopt a completed candidate from an interrupted iteration.

After building both players and installing `chess`, `python tests/check_node_match.py` checks that budgets follow players across color reversals, verifies scoring with both sides to move and compares a complete pair against the release.

These checks protect the control. A new architecture is free to disagree on every move.
