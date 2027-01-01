"""Build passively instrumented hh_audit.exe and sh_audit.exe in research/audit/build/."""

import os
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SIMPLE = REPO / "research/simple"
ENGINE = REPO / "heracles/engine"
WORK = REPO / "heracles/build/ceiling/work"
OUT = HERE / "build"
SRC = OUT / "src"

HH_EXE = OUT / ("hh_audit.exe" if os.name == "nt" else "hh_audit")
SH_EXE = OUT / ("sh_audit.exe" if os.name == "nt" else "sh_audit")


def edit(text, *subs):
    for old, new in subs:
        c = text.count(old)
        if c != 1:
            raise ValueError(f"Expected 1 occurrence, got {c}: {old[:80]!r}")
        text = text.replace(old, new, 1)
    return text


def build_hh():
    SRC.mkdir(parents=True, exist_ok=True)
    eval_c = (SIMPLE / "evaluation.c").read_text(encoding="utf-8")
    eval_c = edit(
        eval_c,
        ("Score nnue_eval_board(const Board *b)\n{",
         "unsigned long long hh_nnue_misses = 0, hh_eval_calls = 0, hh_eval_hits = 0;\n"
         "Score nnue_eval_board(const Board *b)\n{\n    ++hh_nnue_misses;"),
        ("#include \"eval.c\"\n",
         "#define eval_position raw_eval_position\n#include \"eval.c\"\n#undef eval_position\n"
         "Score eval_position(const Board *b) {\n"
         "    ++hh_eval_calls;\n"
         "    unsigned long long before = hh_nnue_misses;\n"
         "    Score sc = raw_eval_position(b);\n"
         "    if (hh_nnue_misses == before) ++hh_eval_hits;\n"
         "    return sc;\n}\n"),
    )
    (SRC / "hh_eval.c").write_text(eval_c, encoding="utf-8")

    search_c = (SIMPLE / "search.c").read_text(encoding="utf-8")
    search_c = edit(
        search_c,
        ("static Turn turn;\n",
         "static Turn turn;\n"
         "extern unsigned long long hh_nnue_misses, hh_eval_calls, hh_eval_hits;\n"
         "unsigned long long hh_ab_entries, hh_q_entries, hh_make_moves, hh_null_moves;\n"
         "unsigned long long hh_tt_probes, hh_tt_hits, hh_tt_cuts, hh_see_calls, hh_movegens;\n"
         "void hh_reset_stats(void) {\n"
         "    hh_nnue_misses = hh_eval_calls = hh_eval_hits = 0;\n"
         "    hh_ab_entries = hh_q_entries = hh_make_moves = hh_null_moves = 0;\n"
         "    hh_tt_probes = hh_tt_hits = hh_tt_cuts = hh_see_calls = hh_movegens = 0;\n}\n"),
        ("static bool losing_capture(const Board *b, HMove m)\n{\n"
         "    return !MV_IS_PROMO(m) && victim(b, m) < PC_TYPE(b->sq[MV_FROM88(m)]) &&\n"
         "           !see_ge(b, m, 0);\n}",
         "static bool losing_capture(const Board *b, HMove m)\n{\n"
         "    if (MV_IS_PROMO(m) || victim(b, m) >= PC_TYPE(b->sq[MV_FROM88(m)])) return false;\n"
         "    ++hh_see_calls;\n    return !see_ge(b, m, 0);\n}"),
        ("    if (!make_move(b, move, &undo)) return -SCORE_INF;\n",
         "    if (!make_move(b, move, &undo)) return -SCORE_INF;\n    ++hh_make_moves;\n"),
        ("static int quiescence(Board *b, int alpha, int beta, int ply, bool check, bool frontier)\n{\n"
         "    if (exhausted()) return 0;\n",
         "static int quiescence(Board *b, int alpha, int beta, int ply, bool check, bool frontier)\n{\n"
         "    ++hh_q_entries;\n    if (exhausted()) return 0;\n"),
        ("    TTEntry *entry = tt_probe(b->hash, b->hash_hi);\n"
         "    HMove hash = entry ? entry->move : MV_NONE;\n"
         "    if (entry) {\n"
         "        int score = tt_score_to_search(entry->score, ply);\n"
         "        if (proves_bound(entry, score, alpha, beta)) return score;\n    }",
         "    ++hh_tt_probes;\n    TTEntry *entry = tt_probe(b->hash, b->hash_hi);\n"
         "    HMove hash = entry ? entry->move : MV_NONE;\n"
         "    if (entry) {\n        ++hh_tt_hits;\n"
         "        int score = tt_score_to_search(entry->score, ply);\n"
         "        if (proves_bound(entry, score, alpha, beta)) { ++hh_tt_cuts; return score; }\n    }"),
        ("        list.count = movegen_all(b, list.move);\n",
         "        ++hh_movegens;\n        list.count = movegen_all(b, list.move);\n"),
        ("static int search(Board *b, int alpha, int beta, int ply, int depth,\n"
         "                  bool check, bool cut, bool allow_pass, HMove excluded)\n{\n    if (exhausted()) return 0;\n",
         "static int search(Board *b, int alpha, int beta, int ply, int depth,\n"
         "                  bool check, bool cut, bool allow_pass, HMove excluded)\n{\n    ++hh_ab_entries;\n    if (exhausted()) return 0;\n"),
        ("    TTEntry *entry = tt_probe(b->hash, b->hash_hi);\n"
         "    HMove hash = entry && !excluded ? entry->move : MV_NONE;\n",
         "    ++hh_tt_probes;\n    TTEntry *entry = tt_probe(b->hash, b->hash_hi);\n"
         "    if (entry) ++hh_tt_hits;\n    HMove hash = entry && !excluded ? entry->move : MV_NONE;\n"),
        ("        proves_bound(entry, stored, alpha, beta)) return stored;\n",
         "        proves_bound(entry, stored, alpha, beta)) { ++hh_tt_cuts; return stored; }\n"),
        ("            make_null_move(b, &undo);\n",
         "            ++hh_null_moves;\n            make_null_move(b, &undo);\n"),
        ("    if (!make_move(b, move, &undo)) return false;\n",
         "    if (!make_move(b, move, &undo)) return false;\n    ++hh_make_moves;\n"),
        ("    list.count = movegen_quiet(b, list.move);\n",
         "    ++hh_movegens;\n    list.count = movegen_quiet(b, list.move);\n"),
        ("    list.count = movegen_tactical(b, list.move);\n",
         "    ++hh_movegens;\n    list.count = movegen_tactical(b, list.move);\n"),
        ("    turn = (Turn){.limit = nodes};\n",
         "    hh_reset_stats();\n    turn = (Turn){.limit = nodes};\n"),
    )
    # Wrap SEE and movegen_tactical_min cleanly without brittle text replaces
    search_c = search_c.replace(
        "#include \"policy.h\"\n",
        "#include \"policy.h\"\n"
        "extern unsigned long long hh_see_calls, hh_movegens;\n"
        "static inline int hh_see_ge(const Board *b, HMove m, int th) { ++hh_see_calls; return see_ge(b, m, th); }\n"
        "static inline int hh_mg_tq(const Board *b, HMove *mv, int mp) { ++hh_movegens; return movegen_tactical_q(b, mv, mp); }\n"
        "#define see_ge hh_see_ge\n"
        "#define movegen_tactical_q hh_mg_tq\n",
        1,
    )
    # Remove duplicate ++hh_see_calls inside losing_capture since macro counts it
    search_c = search_c.replace("    ++hh_see_calls;\n    return !see_ge(b, m, 0);", "    return !see_ge(b, m, 0);")
    (SRC / "hh_search.c").write_text(search_c, encoding="utf-8")

    uci_c = (SIMPLE / "uci.c").read_text(encoding="utf-8")
    uci_c = edit(
        uci_c,
        ("static int trace;\n",
         "static int trace;\n"
         "extern unsigned long long hh_nnue_misses, hh_eval_calls, hh_eval_hits;\n"
         "extern unsigned long long hh_ab_entries, hh_q_entries, hh_make_moves, hh_null_moves;\n"
         "extern unsigned long long hh_tt_probes, hh_tt_hits, hh_tt_cuts, hh_see_calls, hh_movegens;\n"),
        ('    printf("info nodes %" PRIu32 "\\n", r.nodes);\n',
         '    printf("info nodes %" PRIu32 "\\n", r.nodes);\n'
         '    printf("info string audit entries %llu ab %llu q %llu make %llu null %llu eval %llu miss %llu hit %llu ttp %llu tth %llu ttc %llu see %llu mg %llu\\n",\n'
         '           (unsigned long long)r.nodes, hh_ab_entries, hh_q_entries, hh_make_moves, hh_null_moves,\n'
         '           hh_eval_calls, hh_nnue_misses, hh_eval_hits, hh_tt_probes, hh_tt_hits, hh_tt_cuts, hh_see_calls, hh_movegens);\n'),
    )
    (SRC / "hh_uci.c").write_text(uci_c, encoding="utf-8")

    cc = os.getenv("CC", "gcc")
    cf = ["-O3", "-march=native", "-std=gnu11", "-fwrapv", "-Wall", "-Wextra",
          "-Wno-unused-parameter", "-Wno-unused-function",
          "-I", str(SIMPLE), "-I", str(ENGINE),
          "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31"]
    srcs = [SRC / "hh_uci.c", SRC / "hh_search.c", SRC / "hh_eval.c",
            SIMPLE / "history.c", ENGINE / "board.c", ENGINE / "movegen.c", ENGINE / "tt.c"]
    subprocess.run([cc, *cf, *[str(s) for s in srcs], "-o", str(HH_EXE)], check=True)
    print("Built", HH_EXE)


def build_sh():
    SRC.mkdir(parents=True, exist_ok=True)
    sf = WORK / "sf"

    # 1. Instrumented Heracles eval bridge (reuses exact H112 + 512 KiB g_eval_tt)
    hb = (WORK / "herbridge.c").read_text(encoding="utf-8")
    hb = edit(
        hb,
        ("#include \"eval.h\"\n",
         "#include \"eval.h\"\n"
         "void clear_evaluation(void);\n"
         "unsigned long long sh_eval_calls = 0, sh_nnue_misses = 0, sh_eval_hits = 0;\n"
         "void her_clear_eval_tt(void) { clear_evaluation(); }\n"
         "void her_reset_stats(void) { sh_eval_calls = sh_nnue_misses = sh_eval_hits = 0; }\n"),
        ("    return eval_position(&b);\n",
         "    return eval_position(&b);\n"),
    )
    (SRC / "sh_herbridge.c").write_text(hb, encoding="utf-8")

    sh_eval = (SIMPLE / "evaluation.c").read_text(encoding="utf-8")
    sh_eval = edit(
        sh_eval,
        ("Score nnue_eval_board(const Board *b)\n{",
         "extern unsigned long long sh_eval_calls, sh_nnue_misses, sh_eval_hits;\n"
         "Score nnue_eval_board(const Board *b)\n{\n    ++sh_nnue_misses;"),
        ("#include \"eval.c\"\n",
         "#define eval_position raw_eval_position\n#include \"eval.c\"\n#undef eval_position\n"
         "Score eval_position(const Board *b) {\n"
         "    ++sh_eval_calls;\n"
         "    unsigned long long before = sh_nnue_misses;\n"
         "    Score sc = raw_eval_position(b);\n"
         "    if (sh_nnue_misses == before) ++sh_eval_hits;\n"
         "    return sc;\n}\n"),
    )
    (SRC / "sh_eval.c").write_text(sh_eval, encoding="utf-8")

    # 2. Patched SF evaluate.cpp: clean-eval toggle
    ev_cpp = (sf / "evaluate.cpp").read_text(encoding="utf-8")
    ev_cpp = edit(
        ev_cpp,
        ("int lab_her_scale = 0;  // SF units per 1000 Heracles cp; 0 keeps the SF network\n",
         "int lab_her_scale = 0;  // SF units per 1000 Heracles cp; 0 keeps the SF network\n"
         "int lab_clean_eval = 0; // 1 = pure h * lab_her_scale / 1000 (no optimism, no rule50)\n"),
        ("        int h = her_eval(reinterpret_cast<const unsigned char*>(pos.piece_array().data()), pos.side_to_move() == BLACK, pos.key());\n"
         "        int v = h * lab_her_scale / 1000 + optimism * i64(7675) / 91000;\n"
         "        v -= v * pos.rule50_count() / 199;\n",
         "        int h = her_eval(reinterpret_cast<const unsigned char*>(pos.piece_array().data()), pos.side_to_move() == BLACK, pos.key());\n"
         "        int v = h * lab_her_scale / 1000;\n"
         "        if (!lab_clean_eval) {\n"
         "            v += optimism * i64(7675) / 91000;\n"
         "            v -= v * pos.rule50_count() / 199;\n"
         "        }\n"),
    )
    (SRC / "sh_evaluate.cpp").write_text(ev_cpp, encoding="utf-8")

    # 3. Patched SF search.cpp: full passive counters + HerCorrMode + HerLimitMode + HerStats
    s_cpp = (sf / "search.cpp").read_text(encoding="utf-8")
    s_cpp = edit(
        s_cpp,
        ("static unsigned long long lab_entries;  // work counted as Heracles counts it\n",
         "static unsigned long long lab_entries, lab_ab_entries, lab_q_entries, lab_null_moves;\n"
         "static unsigned long long lab_tt_probes, lab_tt_hits, lab_tt_cuts;\n"
         "extern \"C\" {\n"
         "int lab_corr_mode = 0;   // 0=full SF19, 1=off, 2=pawn-only\n"
         "int lab_limit_mode = 0;  // 0=lab_entries, 1=sf_nodes(do_move), 2=nnue_misses, 3=eval_calls\n"
         "int lab_stats = 0;       // 1=print info string audit\n"
         "extern unsigned long long sh_eval_calls, sh_nnue_misses, sh_eval_hits; void her_reset_stats(void);\n"
         "}\n"),
        ("    return 15341 * pcv + 10569 * micv + 12906 * (wnpcv + bnpcv) + cntcv;\n",
         "    if (lab_corr_mode == 1) return 0;\n"
         "    if (lab_corr_mode == 2) return 15341 * pcv;\n"
         "    return 15341 * pcv + 10569 * micv + 12906 * (wnpcv + bnpcv) + cntcv;\n"),
        ("void Search::Worker::start_searching() {\n    lab_entries = 0;\n",
         "void Search::Worker::start_searching() {\n"
         "    lab_entries = lab_ab_entries = lab_q_entries = lab_null_moves = 0;\n"
         "    lab_tt_probes = lab_tt_hits = lab_tt_cuts = 0;\n"
         "    her_reset_stats();\n"),
        ("    auto bestmove = UCIEngine::move(bestThread->rootMoves[0].pv[0], rootPos.is_chess960());\n"
         "    main_manager()->updates.onBestmove(bestmove, ponder);\n",
         "    if (lab_stats) {\n"
         "        std::cout << \"info string audit entries \" << lab_entries\n"
         "                  << \" ab \" << lab_ab_entries << \" q \" << lab_q_entries\n"
         "                  << \" make \" << threads.nodes_searched() << \" null \" << lab_null_moves\n"
         "                  << \" eval \" << sh_eval_calls << \" miss \" << sh_nnue_misses << \" hit \" << sh_eval_hits\n"
         "                  << \" ttp \" << lab_tt_probes << \" tth \" << lab_tt_hits << \" ttc \" << lab_tt_cuts << \"\\n\";\n"
         "    }\n"
         "    auto bestmove = UCIEngine::move(bestThread->rootMoves[0].pv[0], rootPos.is_chess960());\n"
         "    main_manager()->updates.onBestmove(bestmove, ponder);\n"),
        ("void Search::Worker::do_null_move(Position& pos, StateInfo& st, Stack* const ss) {\n",
         "void Search::Worker::do_null_move(Position& pos, StateInfo& st, Stack* const ss) {\n    ++lab_null_moves;\n"),
        ("    ++lab_entries;  // lab: count entries, both at the horizon, as Heracles does\n",
         "    ++lab_entries; ++lab_ab_entries;\n"),
        ("    ++lab_entries;\n",
         "    ++lab_entries; ++lab_q_entries;\n"),
        ("        && (ttData.bound & (ttData.value >= beta ? BOUND_LOWER : BOUND_UPPER)))\n"
         "        return ttData.value;\n",
         "        && (ttData.bound & (ttData.value >= beta ? BOUND_LOWER : BOUND_UPPER)))\n"
         "    { ++lab_tt_cuts; return ttData.value; }\n"),
        ("        || (worker.limits.nodes && lab_entries >= worker.limits.nodes))\n",
         "        || (worker.limits.nodes && (\n"
         "            lab_limit_mode == 0 ? lab_entries :\n"
         "            lab_limit_mode == 1 ? (unsigned long long)worker.threads.nodes_searched() :\n"
         "            lab_limit_mode == 2 ? sh_nnue_misses : sh_eval_calls\n"
         "           ) >= worker.limits.nodes))\n"),
    )
    # Count both main-search and qsearch TT probes/hits
    assert s_cpp.count("    auto [ttHit, ttData, ttWriter] = tt.probe(posKey);\n") == 2
    s_cpp = s_cpp.replace(
        "    auto [ttHit, ttData, ttWriter] = tt.probe(posKey);\n",
        "    ++lab_tt_probes;\n    auto [ttHit, ttData, ttWriter] = tt.probe(posKey);\n    if (ttHit) ++lab_tt_hits;\n",
    )
    # Also count main-search TT cutoffs
    s_cpp = edit(
        s_cpp,
        ("            else\n                return ttData.value;\n",
         "            else { ++lab_tt_cuts; return ttData.value; }\n"),
        ("                if ((ttData.value >= beta) == (-ttDataNext.value >= beta))\n"
         "                    return ttData.value;\n",
         "                if ((ttData.value >= beta) == (-ttDataNext.value >= beta))\n"
         "                { ++lab_tt_cuts; return ttData.value; }\n"),
        ("                if (!is_valid(ttDataNext.value))\n"
         "                    return ttData.value;\n",
         "                if (!is_valid(ttDataNext.value))\n"
         "                { ++lab_tt_cuts; return ttData.value; }\n"),
    )
    # Check node limit in qsearch too only if we want exactness? Keep SF's exact check_time semantics by default,
    # and check if lab_entries overshoots limits.nodes!
    (SRC / "sh_search.cpp").write_text(s_cpp, encoding="utf-8")

    # 4. Patched SF engine.cpp: new UCI options + clear_evaluation hook
    eng_cpp = (sf / "engine.cpp").read_text(encoding="utf-8")
    eng_cpp = edit(
        eng_cpp,
        ("extern int lab_her_scale;\nextern \"C\" void her_init(void);\n",
         "extern int lab_her_scale, lab_clean_eval;\n"
         "static int lab_clear_eval_tt = 0;\n"
         "extern \"C\" {\n"
         "extern int lab_corr_mode, lab_limit_mode, lab_stats;\n"
         "void her_init(void); void her_clear_eval_tt(void);\n"
         "}\n"),
        ("    options.add(\"HerScale\", Option(0, 0, 100000, [](const Option& o) { her_init(); lab_her_scale = int(o); return std::nullopt; }));\n",
         "    options.add(\"HerScale\", Option(0, 0, 100000, [](const Option& o) { her_init(); lab_her_scale = int(o); return std::nullopt; }));\n"
         "    options.add(\"HerCleanEval\", Option(0, 0, 1, [](const Option& o) { lab_clean_eval = int(o); return std::nullopt; }));\n"
         "    options.add(\"HerCorrMode\", Option(0, 0, 2, [](const Option& o) { lab_corr_mode = int(o); return std::nullopt; }));\n"
         "    options.add(\"HerLimitMode\", Option(0, 0, 3, [](const Option& o) { lab_limit_mode = int(o); return std::nullopt; }));\n"
         "    options.add(\"HerClearEvalTT\", Option(0, 0, 1, [](const Option& o) { lab_clear_eval_tt = int(o); return std::nullopt; }));\n"
         "    options.add(\"HerStats\", Option(0, 0, 1, [](const Option& o) { lab_stats = int(o); return std::nullopt; }));\n"),
        ("    tt.clear(threads);\n    threads.clear();\n",
         "    tt.clear(threads);\n    threads.clear();\n    if (lab_clear_eval_tt) her_clear_eval_tt();\n"),
    )
    (SRC / "sh_engine.cpp").write_text(eng_cpp, encoding="utf-8")

    cc, cxx = os.getenv("CC", "gcc"), os.getenv("CXX", "g++")
    cxxf = ["-std=c++17", "-O3", "-funroll-loops", "-fno-exceptions", "-DNDEBUG",
            "-DIS_64BIT", "-DUSE_POPCNT", "-DUSE_SSE2", "-DUSE_SSSE3", "-DUSE_SSE41", "-DUSE_AVX2",
            "-msse", "-msse3", "-mpopcnt", "-mssse3", "-msse4.1", "-mavx2", "-mbmi",
            "-DARCH=x86-64-avx2", "-fconstexpr-ops-limit=500000000",
            "-Wa,-muse-unaligned-vector-move", "-I", str(sf)]
    cf = ["-O3", "-march=native", "-Wa,-muse-unaligned-vector-move", "-std=gnu11",
          "-I", str(SIMPLE), "-I", str(ENGINE), "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31"]

    objs_new = []
    for name, src_path, is_cpp in [
        ("sh_search.o", SRC / "sh_search.cpp", True),
        ("sh_evaluate.o", SRC / "sh_evaluate.cpp", True),
        ("sh_engine.o", SRC / "sh_engine.cpp", True),
        ("sh_herbridge.o", SRC / "sh_herbridge.c", False),
        ("sh_eval.o", SRC / "sh_eval.c", False),
    ]:
        obj = OUT / name
        cmd = ([cxx, *cxxf] if is_cpp else [cc, *cf]) + ["-c", str(src_path), "-o", str(obj)]
        subprocess.run(cmd, check=True)
        objs_new.append(obj)

    obj_dir = WORK / "obj"
    sf_reused = [
        "main.o", "attacks.o", "benchmark.o", "bitboard.o", "misc.o", "movegen.o",
        "movepick.o", "position.o", "thread.o", "timeman.o", "tt.o", "uci.o",
        "ucioption.o", "tune.o", "tbprobe.o", "score.o", "memory.o", "network.o",
        "nnue_accumulator.o", "nnue_misc.o", "full_threats.o", "half_ka_v2_hm.o",
        "pp_3wide.o", "bridge.o", "h_board.o", "h_movegen.o", "h_tt.o",
    ]
    link = [cxx, "-static", "-o", str(SH_EXE),
            *[str(o) for o in objs_new],
            *[str(obj_dir / o) for o in sf_reused],
            "-lpthread", "-Wl,--stack,33554432"]
    subprocess.run(link, check=True)
    print("Built", SH_EXE)


if __name__ == "__main__":
    build_hh()
    build_sh()
