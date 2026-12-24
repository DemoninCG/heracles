"""Observer: sample full network evaluations of the host engine with window, parent data and partial sums in guest lane order."""
from pathlib import Path
import re, subprocess as sp, sys, threading, time
sys.path.insert(0, "/home/corban/heracles/heracles/review/measurement/v35/speed")
import build, lab
E = build.TREE / "heracles/engine"
s = (E / "search.c").read_text(); nn = (E / "nnue.c").read_text()
def sub(t, a, b, n=1):
    assert a in t, a
    return t.replace(a, b, n)
# lane order of the guest, in groups
groups = []; mode = None
for l in (E / "nnue_lanes.h").read_text().splitlines():
    if re.match(r"\s*(HOT\(\)|COLD\(\d+\))", l): groups.append([])
    m = re.match(r"\s*[LW]\((\d),\s*(\d+),\s*(\d+)", l)
    if m: groups[-1] += [int(m.group(2)), int(m.group(3))]
assert sum(map(len, groups)) == 112 and len({x for g in groups for x in g}) == 112
print(len(groups), "groups", [len(g) for g in groups])
G = len(groups)
order = [x for g in groups for x in g]
HDR = f'''#include <stdio.h>
#ifndef OBS_H
#define OBS_H
#define OG {G}
static const unsigned char o_lane[112] = {{{",".join(map(str, order))}}};
static const unsigned char o_len[OG] = {{{",".join(str(len(g)) for g in groups)}}};
typedef struct {{ short f[24]; int s[2*OG], p[2*OG], g[2*OG]; }} ORec;
static ORec o_ctx; static FILE *o_f; static unsigned long o_n, o_stride = 31;
static struct {{ unsigned h, stm; int s[2*OG]; }} o_ring[256];
static short o_pe[140]; static unsigned char o_px[140];
#endif
'''
nn = HDR + sub(nn, '''        int16_t mat_stm = (b->side == WHITE) ? b->mat : (int16_t)(-b->mat);
        return (Score)((sum >> 4) + mat_stm);''', '''        int16_t mat_stm = (b->side == WHITE) ? b->mat : (int16_t)(-b->mat);
        {
            int t = (int)NNUE_B1[bkt], k = 0; int (*r)[2*OG]; unsigned at = b->ply & 255;
            for (int v = 0; v < 2; v++) {
                const int32_t *a = v ? acc->b : acc->w; int role = (v == 0) == (b->side == WHITE) ? 0 : NNUE_H; const unsigned char *q = o_lane;
                for (int g = 0; g < OG; g++) {
                    for (int i = 0; i < o_len[g]; i++) { int l = *q++; unsigned x = a[l >> 1]; int c = l & 1 ? (short)((x + 0x8000u) >> 16) : (short)x; if (c > 0) { if (c > NNUE_ACC_MAX) c = NNUE_ACC_MAX; t += OLUT(bkt, role + l, c); } }
                    o_ring[at].s[k++] = t;
                }
            }
            if (t != sum) { fprintf(stderr, "sum %d %d\\n", t, (int)sum); exit(9); }
            o_ring[at].h = b->hash; o_ring[at].stm = b->side;
            if (o_f && o_n++ % o_stride == 0) {
                unsigned p = (b->ply - 1) & 255, g = (b->ply - 2) & 255;
                o_ctx.f[2] = b->side; o_ctx.f[3] = bkt; o_ctx.f[4] = b->phase; o_ctx.f[7] = (sum >> 4) + mat_stm; o_ctx.f[8] = mat_stm;
                o_ctx.f[17] = b->ply > 0 && o_ring[p].h == (unsigned)b->hist_hash[b->ply - 1] && o_ring[p].stm != b->side;
                o_ctx.f[18] = b->ply > 1 && o_ring[g].h == (unsigned)b->hist_hash[b->ply - 2] && o_ring[g].stm == b->side;
                memcpy(o_ctx.s, o_ring[at].s, sizeof o_ctx.s); memcpy(o_ctx.p, o_ring[p].s, sizeof o_ctx.s); memcpy(o_ctx.g, o_ring[g].s, sizeof o_ctx.s);
                fwrite(&o_ctx, sizeof o_ctx, 1, o_f);
            }
        }
        return (Score)((sum >> 4) + mat_stm);''')
m = re.search(r"static int16_t g_nnue_lut\[[^\n]*|int16_t g_nnue_lut\[[^\n]*", nn); print(m.group(0))
nn = nn.replace("OLUT(bkt, role + l, c)", "((const int16_t (*)[128][2])&g_nnue_lut[bkt][0])[(role ? NNUE_H2 : 0) + (l >> 1)][c >> 2][l & 1]")
SET = '''#define OSET(kind, d, a, z, ply) do { short *f = o_ctx.f; f[0] = (kind); f[1] = (d); f[5] = (a); f[6] = (z); f[9] = 0; f[19] = (ply); f[10] = (ply) ? o_pe[(ply) - 1] : 32767; f[11] = (ply) > 1 ? o_pe[(ply) - 2] : 32767; f[20] = (ply) ? o_px[(ply) - 1] : 0; \\
  HMove m_ = b->acc > g_nnue_acc ? 1 : 0; if ((kind) >= 2 && (ply) && !PLY((ply) - 1).move) m_ = 0; if (!(kind) && (ply) && !PLY((ply) - 1).move) m_ = 0; const NnueAcc *q_ = b->acc; f[12] = !m_ ? 0 : q_->rk_pc ? 4 : q_->mv_pc != q_->mv_to_pc ? 3 : q_->cap_pc ? 2 : 1; f[13] = m_ ? PC_TYPE(q_->cap_pc) : 0; f[14] = m_ ? PC_TYPE(q_->mv_pc) : 0; f[15] = tte ? TT_FLAG(tte) : 0; f[16] = tte ? tt_score_to_search(tte->score, ply) : 0; } while (0)
'''
s = sub(s, 'AB_LINK SearchCtx g_ctx;', SET + 'AB_LINK SearchCtx g_ctx;')
s = sub(s, "        stand_pat = quiet_stand(b, alpha, beta, ply, mode);", "        OSET(mode ? 1 : 0, 0, alpha, beta, ply); { unsigned long n_ = o_n; stand_pat = quiet_stand(b, alpha, beta, ply, mode); o_pe[ply] = stand_pat; o_px[ply] = o_n != n_ ? 1 : 2; }")
s = sub(s, "            static_eval = eval_position(b);", "            OSET(pv_node ? 3 : 2, depth, alpha, beta, ply); o_ctx.f[9] = corr_read(b, ply, 0); { unsigned long n_ = o_n; static_eval = eval_position(b); o_px[ply] = o_n != n_ ? 1 : 2; }")
s = sub(s, "            PLY(ply).ev = static_eval;", "            PLY(ply).ev = static_eval; o_pe[ply] = static_eval;")
s = sub(s, "        PLY(ply).ev = EV_NONE;\n        improving = 0;\n    } else {", "        PLY(ply).ev = EV_NONE; o_pe[ply] = 32767;\n        improving = 0;\n    } else {")
s = sub(s, "            PLY(ply).ev = EV_NONE;\n            improving = 0;", "            PLY(ply).ev = EV_NONE; o_pe[ply] = static_eval; o_px[ply] = 3;\n            improving = 0;")
Path("search_obs.c").write_text(s); Path("nnue_obs.c").write_text(nn)
main = Path("../stats/acc_dump.c").read_text()
i, j = main.index("static void unpack"), main.index("int main")
main = main[:i] + main[j:]
main = main.replace("static void stat_hook(const void *b, const void *cur, int bkt);", "").replace("nnue_hook.c", "nnue_obs.c").replace('"search.c"', '"search_obs.c"').replace("df = fopen(argv[2], \"wb\");", "o_f = fopen(argv[2], \"wb\"); if (argc > 3) o_stride = atoi(argv[3]);").replace("fclose(df)", "fclose(o_f)").replace("evn", "o_n", 9).replace("static unsigned long o_n; ", "")
Path("obs_main.c").write_text(main)
sp.run(["gcc", "-O2", "-w", "-std=gnu99", "-DP6_NATIVE", *build.FLAGS, "-I", str(E), "-I", ".", "obs_main.c", "-o", "obs_main"], check=True)
t = time.time(); res = {}; ps = []
for x in lab.suites():
    if x["key"] in lab.MAIN:
        ps.append((x, sp.Popen(["./obs_main", str(x["nodes"]), f"obs_{x['key']}.bin", "31"], stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.PIPE, text=True)))
def go(x, p): res[x["key"]] = p.communicate("\n".join(x["lines"]) + "\n") + (p.returncode,)
th = [threading.Thread(target=go, args=a) for a in ps]
[q.start() for q in th]; [q.join() for q in th]
for k, (o, e, rc) in res.items():
    print(k, rc, len(o.splitlines()), "searches", sum(int(l.split()[3]) for l in o.splitlines()), "nodes;", e.strip()[-200:])
print(round(time.time() - t, 1), "s")
