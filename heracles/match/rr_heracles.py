#!/home/corban/chessmaster/.venv/bin/python3
"""Dedicated Chess Computer Anchor Harness for Heracles 1.0 (Macintosh Plus, 68000).

Reuses the exact `chessmaster/eval/scripts/anchor_rr_chess` tournament framework
(17 dedicated chess computer anchors in MAME, 40/2 tournament timing, clean 4-ply
openings from `eval/openings.json`, board verification, resignation handling,
CPU temperature guard, adaptive Gaussian + family-diversity opponent selection,
and Laplace Monte Carlo FIDE/human-scale variant fitting via `fit_variant.py`),
while storing all Heracles game records cleanly under `heracles/match/rr_runs/`
without modifying `/home/corban/chessmaster`.

Usage:
  ./rr_heracles.py smoke [--anchor amsterd] [--opening 0] [--max-plies 20]
  ./rr_heracles.py game  --white heracles-mac-40in2 --black amsterd --opening 0
  ./rr_heracles.py adaptive [--variant heracles-mac-40in2] [--games 40] [--workers 5]
  ./rr_heracles.py fit [--variant heracles-mac-40in2]
"""

import argparse
import collections
import glob
import json
import math
import os
import random
import signal
import sys
import time
from multiprocessing import Pool, Value

import chess
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
CM_ROOT = "/home/corban/chessmaster"
CM_RR_SCRIPTS = os.path.join(CM_ROOT, "eval", "scripts", "anchor_rr_chess")
CM_POOL_ROOT = os.path.join(CM_ROOT, "eval", "runs", "anchor_rr_chess")
DEFAULT_OUT = os.path.join(HERE, "rr_runs")
DEFAULT_DISK = os.path.abspath(os.path.join(HERE, "../build/heracles_boot_800k.dsk"))

# Ensure headless MAME anchors use dummy SDL video driver (same as rr_run.py)
if not os.environ.get("RR_NO_DUMMY_VIDEO"):
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

for _p in (HERE, CM_RR_SCRIPTS):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mac_driver import HeraclesMacWorker  # noqa: E402
import rr_adapters as A  # noqa: E402
import rr_game  # noqa: E402
import rr_run  # noqa: E402
import fit_variant as V  # noqa: E402
import adaptive_pick as AP  # noqa: E402


# ---- Heracles 1.0 Adapter implementing the anchor_rr_chess plugin contract ----

HERACLES_SPECS = {
    "heracles-mac-40in2": {
        "kind": "heracles_mac",
        "system": "macplus",
        "level": "40/2",
        "usable": True,
        "note": "Heracles 1.0 (68000 Mac Plus on Max Plus clock_scale=0.95), authentic 40/2 tournament clock (7200s per 40 moves), 2MB TT, 5000-entry book.",
    },
    "heracles-mac-30s": {
        "kind": "heracles_mac",
        "system": "macplus",
        "level": "30s",
        "usable": True,
        "note": "Heracles 1.0 (68000 Mac Plus on Max Plus clock_scale=0.95), 30s/move preset, 2MB TT, 5000-entry book.",
    },
    "heracles-mac-15s": {
        "kind": "heracles_mac",
        "system": "macplus",
        "level": "15s",
        "usable": True,
        "note": "Heracles 1.0 (68000 Mac Plus on Max Plus clock_scale=0.95), 15s/move preset, 2MB TT, 5000-entry book.",
    },
}

HERACLES_PRIORS = {
    "heracles-mac-40in2": (2200, 200),
    "heracles-mac-30s": (2050, 200),
    "heracles-mac-15s": (1950, 200),
}


class HeraclesMacAdapter:
    """Adapter for real 68000 Heracles 1.0 running on Max Plus (--clock-scale 0.95)."""

    def __init__(self, name, spec, workdir, disk=None, clock_scale=0.95):
        self.name = name
        self.spec = spec
        self.workdir = workdir
        self.disk = disk or os.environ.get("HERACLES_DISK") or DEFAULT_DISK
        self.clock_scale = float(os.environ.get("HERACLES_CLOCK_SCALE", str(clock_scale)))
        self.hw = None
        self.T0 = 0.0
        self.level = spec.get("level", "40/2")
        # 40/2 tournament clock state (emulated 68000 seconds)
        self.moves_played = 0
        self.rem_s = 7200.0
        self.total_nodes = 0
        self.total_ticks = 0
        self.book_hits = 0

    def start(self, level):
        self.level = level
        os.makedirs(self.workdir, exist_ok=True)
        self.hw = HeraclesMacWorker(self.disk, clock_scale=self.clock_scale, core="jit")
        self.hw.new_game()
        self.moves_played = 0
        self.rem_s = 7200.0
        self.T0 = 0.0
        return {
            "engine": "Heracles 1.0 (MC68000)",
            "disk": os.path.basename(self.disk),
            "clock_scale": self.clock_scale,
            "tt_bytes": self.hw.tt_bytes,
            "level": str(self.level),
            "book": True,
        }

    def enter_opening(self, moves):
        self.hw.new_game()
        for uci in moves:
            self.hw.play_move(uci)
        # Count opening moves toward the 40-move period (2 moves per side for 4-ply opening)
        self.moves_played = len(moves) // 2
        self.T0 = 0.0

    def human_move(self, board, uci):
        self.hw.play_move(uci)
        self.T0 = 0.0

    def _alloc_ticks(self):
        lv = str(self.level)
        if lv == "40/2":
            # Authentic 40 moves / 2 hours (7200s per 40-move cycle)
            in_cycle = self.moves_played % 40
            if self.moves_played > 0 and in_cycle == 0:
                self.rem_s += 7200.0
            moves_left = 40 - in_cycle
            # Target ~150-175s mean per move (matching dedicated anchors & CM2000 L6)
            # Soft limit is 0.78x of per-move slice because ID finishes the current
            # iteration after crossing soft_ticks; hard limit caps overshoots cleanly.
            base = self.rem_s / max(moves_left + 1.5, 1.0)
            soft_s = max(2.0, min(base * 0.78, 155.0))
            hard_s = max(soft_s * 1.25, min(base * 2.1, self.rem_s * 0.45, 340.0))
            if self.rem_s < 120.0:
                soft_s = max(1.0, self.rem_s / max(moves_left + 2.0, 2.0) * 0.7)
                hard_s = max(soft_s * 1.5, min(self.rem_s * 0.35, 30.0))
        else:
            sec = float(lv.rstrip("s"))
            soft_s = sec * 0.85
            hard_s = sec * 1.35
        return max(1, int(round(soft_s * 60.15))), max(1, int(round(hard_s * 60.15)))

    def machine_move(self, board):
        soft_t, hard_t = self._alloc_ticks()
        # max_nodes=0xFFFFFFFF enables Heracles's built-in 5000-entry GM opening book
        res = self.hw.search(soft_ticks=soft_t, hard_ticks=hard_t, max_nodes=0xFFFFFFFF)
        uci = res["move"]
        ticks = int(res["ticks"])
        if res["nodes"] == 0 and res["depth"] == 0:
            self.book_hits += 1
            secs = 0.05
        else:
            secs = max(ticks / 60.15, 0.05)
            self.total_nodes += int(res["nodes"])
            self.total_ticks += max(ticks, 1)
        self.hw.play_move(uci)
        self.moves_played += 1
        self.rem_s = max(1.0, self.rem_s - secs)
        return uci, secs

    def check(self, board):
        got_fen = self.hw.get_fen()
        got_board = got_fen.split()[0] if got_fen else ""
        exp_board = board.board_fen()
        if got_board == exp_board:
            return []
        return [f"heracles fen mismatch: got {got_board!r} expected {exp_board!r}"]

    def close(self):
        if self.hw is not None:
            try:
                self.hw.close()
            except Exception:
                pass
            self.hw = None


class _HeraclesPluginMod:
    KINDS = ["heracles_mac"]
    REGISTRY_UPDATES = HERACLES_SPECS

    @staticmethod
    def make_adapter(name, spec, workdir):
        return HeraclesMacAdapter(name, spec, workdir)


def register_heracles():
    A.KIND_PLUGINS["heracles_mac"] = _HeraclesPluginMod
    for name, spec in HERACLES_SPECS.items():
        A.REGISTRY[name] = dict(spec)
    for name, pri in HERACLES_PRIORS.items():
        rr_run.VARIANT_PRIORS[name] = pri


register_heracles()


# ---- Pool-aware Adaptive Scheduler (reads pool from CM_POOL_ROOT, games from out_root) ----

class HeraclesScheduler(AP.Scheduler):
    """Same Gaussian + family-diversity scheduler as adaptive_pick.Scheduler,
    reading anchor pool posterior from `pool_root` and Heracles games from `out_root`."""

    def __init__(self, pool_root, out_root, variant, total, seed=20261214,
                 prior=None, draws=400, max_stops=12, allowed_anchors=None, log=print):
        self.pool_root = pool_root
        self.out_root = out_root
        anchors, D, th, _, rungs = V.extended_pool(
            pool_root, os.path.join(pool_root, "derived"), draws, use_derived=True
        )
        usable = [
            a for a in anchors
            if A.REGISTRY.get(a, {}).get("usable")
            and A.colour_ok(a, True) and A.colour_ok(a, False)
            and (allowed_anchors is None or a in allowed_anchors)
        ]
        kinds = {a: A.REGISTRY[a]["kind"] for a in anchors}
        self.rungs = rungs
        self.root = out_root
        self.variant = variant
        self.total = total
        self.seed = seed
        self.sigma_pool = AP.SIGMA_POOL
        self.boost = AP.BOOST
        self.cap = AP.CAP
        self.draws = draws
        self.max_stops = max_stops
        self.log = log
        self.prior = prior if prior is not None else rr_run.VARIANT_PRIORS[variant]
        self.anchors = anchors
        self.th = th
        self.Sigma = None
        self.kinds = kinds
        self.D = D
        self.n = len(anchors)
        self.idx = {a: i for i, a in enumerate(anchors)}
        self.usable = usable
        self.kappa = math.exp(th[self.n + 2])
        self.h = {a: float(th[self.idx[a]]) for a in usable}
        self.sigma = self.sigma_pool / self.kappa
        order = list(AP.clean_openings())
        random.Random(f"openings-{variant}-{seed}").shuffle(order)
        self.order = order
        self.used = {a: {"white": set(), "black": set()} for a in usable}
        self.scored = []
        self.family_log = []
        self.inflight = {}
        self.replay = []
        self.stops = 0
        self.picked = 0
        self._est = None
        self.load_existing()


# ---- Worker & Commands ----

_PAUSED_SHARED = None


def _init_worker(paused_val, disk_path, clock_scale):
    global _PAUSED_SHARED
    _PAUSED_SHARED = paused_val
    os.environ["HERACLES_DISK"] = disk_path
    os.environ["HERACLES_CLOCK_SCALE"] = str(clock_scale)
    register_heracles()
    rr_game.PAUSED = lambda: float(_PAUSED_SHARED.value)


def _play_one(args):
    game, out_dir, max_plies, wall_limit_s = args
    t0 = time.time()
    rec = rr_game.play(game, out_dir, max_plies=max_plies, wall_limit_s=wall_limit_s)
    return rec, round(time.time() - t0, 1)


def cmd_game(a):
    os.environ["HERACLES_DISK"] = a.disk
    os.environ["HERACLES_CLOCK_SCALE"] = str(a.clock_scale)
    gid = AP.gid_of(a.white, a.black, a.opening)
    game = {"gid": gid, "white": a.white, "black": a.black, "opening_index": a.opening}
    print(f"Playing {gid} (opening #{a.opening}, max_plies={a.max_plies}) -> {a.out}", flush=True)
    rec = rr_game.play(game, a.out, max_plies=a.max_plies, wall_limit_s=a.wall_limit)
    print(json.dumps({
        "gid": rec["gid"],
        "end": rec["end"],
        "result": rec["result"],
        "plies": rec.get("plies_played"),
        "wall_s": rec.get("wall_s"),
        "stats": rec.get("stats"),
        "stop": rec.get("stop"),
    }, indent=2), flush=True)


def cmd_smoke(a):
    a.white = a.variant
    a.black = a.anchor
    cmd_game(a)


def cmd_adaptive(a):
    os.makedirs(os.path.join(a.out, "games"), exist_ok=True)
    prior = tuple(a.prior) if a.prior else rr_run.VARIANT_PRIORS[a.variant]
    allowed = set(a.anchors) if a.anchors else None
    sched = HeraclesScheduler(
        CM_POOL_ROOT, a.out, a.variant, a.games,
        seed=a.seed, prior=prior, max_stops=a.max_stops,
        allowed_anchors=allowed,
    )
    print(f"adaptive run of {a.variant}: target {a.games} scored games, "
          f"{len(sched.scored)} already on disk, {len(sched.replay)} unfinished to replay, "
          f"{a.workers} worker(s), out={a.out}", flush=True)
    print(sched.table(), flush=True)

    paused_val = Value("d", 0.0)
    sensors = rr_run.find_temp_sensors()
    guard = None
    if sensors and a.pause_temp > 0:
        cur_t = rr_run.read_temp(sensors)
        print(f"temperature guard: pause at {a.pause_temp:.0f} C, resume at {a.resume_temp:.0f} C, "
              f"now {cur_t:.0f} C ({', '.join(sensors)})", flush=True)
        guard = rr_run.TempGuard(
            sensors, a.pause_temp, a.resume_temp, 1.0,
            os.path.join(a.out, "temp.csv"), paused_val,
        )
        guard.start()

    pool = Pool(
        processes=a.workers,
        initializer=_init_worker,
        initargs=(paused_val, a.disk, a.clock_scale),
    )
    pending = {}  # AsyncResult -> game dict

    def submit_more():
        while len(pending) < a.workers and sched.can_start():
            g = sched.next_game()
            if g is None:
                break
            print(f"START {g['gid']} (scored={len(sched.scored)}/{a.games}, inflight={len(pending)+1})", flush=True)
            ar = pool.apply_async(_play_one, ((g, a.out, a.max_plies, a.wall_limit),))
            pending[ar] = g

    try:
        submit_more()
        while pending:
            done_ars = [ar for ar in list(pending) if ar.ready()]
            if not done_ars:
                time.sleep(0.5)
                continue
            for ar in done_ars:
                g = pending.pop(ar)
                try:
                    rec, wall_here = ar.get()
                except Exception as e:
                    print(f"WORKER ERROR on {g['gid']}: {type(e).__name__}: {e}", flush=True)
                    rec = {"gid": g["gid"], "white": g["white"], "black": g["black"],
                           "opening_index": g["opening_index"], "result": None, "end": f"worker error: {e}"}
                    wall_here = 0.0
                sched.finished(g["gid"])
                print(f"DONE {json.dumps({'gid': rec.get('gid'), 'end': rec.get('end'), 'result': rec.get('result'), 'plies': rec.get('plies_played'), 'wall_s': wall_here, 'stats': rec.get('stats')})}", flush=True)
                est, sd = sched.estimate()
                print(f"PROGRESS scored={len(sched.scored)}/{a.games} est_with_prior={est:.0f} +/- {sd:.0f}", flush=True)
                submit_more()
    except KeyboardInterrupt:
        print("\nInterrupted; shutting down workers cleanly...", flush=True)
    finally:
        pool.terminate()
        pool.join()
        if guard is not None:
            guard.shutdown()
            guard.join(timeout=3)

    print(f"adaptive run ended: {sched.stop_reason()} ({len(sched.scored)} scored games)", flush=True)
    if sched.scored:
        _run_fit(a.variant, a.out, prior, draws=1500)


def _run_fit(variant, out_dir, prior, draws=1500):
    anchors, D, th, npool, rungs = V.extended_pool(
        CM_POOL_ROOT, os.path.join(CM_POOL_ROOT, "derived"), draws=draws, use_derived=True
    )
    n = len(anchors)
    games, counts = V.variant_games(out_dir, variant, anchors)
    if not games:
        print(f"No scored games found for {variant} in {out_dir}/games/", flush=True)
        return
    post = V.variant_posterior_draws(D, n, games, tuple(prior))
    fp = post["flat_prior"]
    pa = V.per_anchor(th, n, anchors, games, fp["median"])
    sh_val = V.shared_sd(games, anchors)
    res = {
        "variant": variant,
        "n_games": len(games),
        "counts": counts,
        "pool_games": npool,
        "kappa": float(math.exp(th[n + 2])),
        "prior": list(prior),
        "flat_prior": fp,
        "with_prior": post["with_prior"],
        "anchors_fixed_at_means": post["anchors_fixed_at_means"],
        "per_anchor": pa,
        "chi2": sum(r["z"] ** 2 for r in pa.values()),
        "shared": {"sd": sh_val[0], "share": sh_val[1]} if sh_val else None,
    }
    print("\n" + V.render(res) + "\n", flush=True)
    # Also save JSON fit report
    fit_path = os.path.join(out_dir, f"fit_{variant}.json")
    with open(fit_path, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=2)
    print(f"Saved FIDE fit report -> {fit_path}", flush=True)


def cmd_fit(a):
    prior = tuple(a.prior) if a.prior else rr_run.VARIANT_PRIORS[a.variant]
    _run_fit(a.variant, a.out, prior, draws=a.draws)


def main():
    ap = argparse.ArgumentParser(description="Dedicated chess computer anchor harness for Heracles 1.0")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add_common(p):
        p.add_argument("--out", default=DEFAULT_OUT)
        p.add_argument("--disk", default=DEFAULT_DISK)
        p.add_argument("--clock-scale", type=float, default=0.95)
        p.add_argument("--max-plies", type=int, default=rr_game.PLY_CAP)
        p.add_argument("--wall-limit", type=float, default=rr_game.WALL_LIMIT_S)

    p_smoke = sub.add_parser("smoke", help="Run a single smoke-test game against a dedicated anchor")
    add_common(p_smoke)
    p_smoke.add_argument("--variant", default="heracles-mac-40in2", choices=list(HERACLES_SPECS))
    p_smoke.add_argument("--anchor", default="amsterd")
    p_smoke.add_argument("--opening", type=int, default=0)
    p_smoke.set_defaults(func=cmd_smoke)

    p_game = sub.add_parser("game", help="Play one specific game")
    add_common(p_game)
    p_game.add_argument("--white", required=True)
    p_game.add_argument("--black", required=True)
    p_game.add_argument("--opening", type=int, default=0)
    p_game.set_defaults(func=cmd_game)

    p_ad = sub.add_parser("adaptive", help="Run adaptive Gaussian tournament against dedicated chess computers")
    add_common(p_ad)
    p_ad.add_argument("--variant", default="heracles-mac-40in2", choices=list(HERACLES_SPECS))
    p_ad.add_argument("--games", type=int, default=30, help="Target scored games")
    p_ad.add_argument("--workers", type=int, default=5)
    p_ad.add_argument("--seed", type=int, default=20261214)
    p_ad.add_argument("--prior", type=float, nargs=2, default=None, metavar=("MEAN", "SD"))
    p_ad.add_argument("--anchors", nargs="+", default=None, help="Optional subset of anchors")
    p_ad.add_argument("--pause-temp", type=float, default=rr_run.DEFAULT_PAUSE_C)
    p_ad.add_argument("--resume-temp", type=float, default=rr_run.DEFAULT_RESUME_C)
    p_ad.add_argument("--max-stops", type=int, default=12)
    p_ad.set_defaults(func=cmd_adaptive)

    p_fit = sub.add_parser("fit", help="Fit FIDE/human-scale rating from completed games")
    p_fit.add_argument("--out", default=DEFAULT_OUT)
    p_fit.add_argument("--variant", default="heracles-mac-40in2", choices=list(HERACLES_SPECS))
    p_fit.add_argument("--prior", type=float, nargs=2, default=None, metavar=("MEAN", "SD"))
    p_fit.add_argument("--draws", type=int, default=1500)
    p_fit.set_defaults(func=cmd_fit)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
