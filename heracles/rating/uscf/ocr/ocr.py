"""ocr.py YEAR PAGE...: split a list page into its columns (after deskewing), Tesseract each, write rows 'year page col name|state|rating|letter'."""
import sys, re, subprocess, os, numpy as np
from PIL import Image, ImageOps
os.environ["OMP_THREAD_LIMIT"] = "1"
Image.MAX_IMAGE_PIXELS = None; Z = float(os.environ.get("Z", 1.4))
ROW = re.compile(r"^(.*?[A-Z)|¢.\]])[\s.,_\-~:;'’«]*[\s.]([A-Z0-9|\]™\[iIl]{1,3})?[\s.«_>/~\-]*([\dOIl|SBZ$&}{\\!?RK]{3,4})\s?(/ ?[\dOIl|]{1,2}|[A-Z$0-9?\]]{0,2})\W*$")
FIX = str.maketrans("OIl|SBZ$&}{\\!?RK", "0111582581111288")
def columns(a):
    """a: ink map (bool). Column boundaries = centres of the wide empty gaps after the rating, found from the projection."""
    p = a.mean(0); k = 9; p = np.convolve(p, np.ones(k) / k, "same")
    lo = p < max(.004, .12 * np.median(p[p > .01])) ; runs = []; s = None
    for x, v in enumerate(lo):
        if v and s is None: s = x
        if not v and s is not None: runs.append((s, x)); s = None
    if s is not None: runs.append((s, len(lo)))
    return [(u, v) for u, v in runs if v - u >= 12], p
def deskew(im):
    from PIL import Image as I
    s = np.asarray(im.resize((im.width // 3, im.height // 3))).astype(float); bg = np.asarray(im.resize((im.width // 60, im.height // 60)).resize((im.width // 3, im.height // 3))).astype(float)
    base = I.fromarray(((s < bg - 25) * 255).astype("uint8")); best = (0, 0.); h, w = s.shape
    def score(t):
        q = np.asarray(base.rotate(t, fillcolor=0))[int(.2 * h):int(.85 * h), int(.1 * w):int(.9 * w)].mean(0); return float((np.diff(q) ** 2).sum())
    for t in np.arange(-3, 3.01, .25): best = max(best, (score(t), t))
    for t in np.arange(best[1] - .25, best[1] + .26, .05): best = max(best, (score(t), t))
    return im.rotate(best[1], resample=Image.BICUBIC, fillcolor=210), best[1]
NARROW = False
def page(y, n, top=.0):
    global NARROW; NARROW = y == 1998
    im = Image.open(f"/tmp/opencode/uscf/pg/{y}/{n:03d}.jpg").convert("L"); im = ImageOps.expand(im, (40, 0, 0, 0), 210)
    im, ang = deskew(im); a = np.asarray(im).astype(float)
    bg = np.asarray(im.resize((im.width // 40, im.height // 40)).resize(im.size)).astype(float); ink = (a < bg - 35)
    body = ink[int(.12 * a.shape[0]):int(.93 * a.shape[0])]
    if top: body = ink[int(top * a.shape[0]):int(.93 * a.shape[0])]
    gaps, p = columns(body); return im, ang, gaps
def bounds(gaps, width):
    if NARROW:                               # 1998: 8 columns, pitch 367, name | state | rating separated by visible gaps
        b = [v for (u, v), nx in zip(gaps, gaps[1:] + [(width, width)]) if v - u >= 55 and 90 <= nx[0] - v <= 330]
    else: b = [v for (u, v), nx in zip(gaps, gaps[1:] + [(width, width)]) if 180 <= nx[0] - v <= 420]
    d = np.diff(b); P = 367. if NARROW else np.median(d[(d > 330) & (d < 520)]) if len(d) else 425
    best, bc = [], []                       # longest chain with steps close to the pitch; fill what is missing
    for s0 in b:
        ch = [s0 + P * k for k in range(-8, 9)]; hit = [(min(b, key=lambda x: abs(x - c)), c) for c in ch]
        good = [round(h) if abs(h - c) < .09 * P else None for h, c in hit]
        if sum(g is not None for g in good) > sum(g is not None for g in best): best, bc = good, ch
    out = []
    for g, c in zip(best, bc):
        x = g if g is not None else c
        if -30 < x < width - .75 * P: out.append(int(max(0, x)))
    return out, P
def flatten(im):
    from PIL import ImageFilter
    sm = im.resize((im.width // 8, im.height // 8), Image.BOX).filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(6)).resize(im.size)
    a, b = np.asarray(im).astype(float), np.asarray(sm).astype(float); q = np.where(b < 120, 255, np.clip(a / np.maximum(b, 1) * 250, 0, 255))
    return Image.fromarray(q.astype("uint8"))
def run(y, n, top=0.0):
    im, ang, gaps = page(y, n, top); b, P = bounds(gaps, im.width); rows, raw = [], 0
    im = flatten(im)
    for c, x in enumerate(b):
        x1 = b[c + 1] if c + 1 < len(b) else min(im.width, int(x + P))
        y0, y1 = (int(.055 * im.height), int(.95 * im.height)) if y == 1998 else (0, im.height); col = im.crop((max(0, x - 12), y0, x1 - 6, y1)); col = ImageOps.autocontrast(col.resize((int(col.width * Z), int(col.height * Z)), Image.LANCZOS), cutoff=(1, 40))
        f = f"/tmp/opencode/uscf/img/col_{os.getpid()}.png"; col.save(f)
        t = subprocess.run(["tesseract", f, "stdout", "--psm", "6", "-c", "preserve_interword_spaces=1", "-c", "tessedit_do_invert=0"], capture_output=True, text=True).stdout
        for l in t.splitlines():
            if not l.strip(): continue
            raw += 1; m = ROW.match(l.strip().upper())
            rows.append("\t".join([str(y), str(n), str(c)] + ([m[1].strip(" .,_-~:;"), m[2] or "", m[3].translate(FIX), m[4]] if m else [""] * 4) + [l.strip()]))
    ok = sum(r.split("\t")[5] != "" for r in rows)
    print(f"{y} p{n} angle {ang:.1f} columns {len(b)} pitch {P:.0f} lines {raw} parsed {ok}", file=sys.stderr, flush=True)
    return rows
FIRST = {1998: 81, 1986: 29, 1987: 31, 1988: 35, 1989: 32, 1990: 33, 1991: 73}
if __name__ == "__main__":
    y = int(sys.argv[1]); os.makedirs("/tmp/opencode/uscf/rows", exist_ok=True)
    for a in sys.argv[2:]:
        n = int(a); out = f"/tmp/opencode/uscf/rows/{y}_{n:03d}.tsv"
        if os.path.exists(out): continue
        r = run(y, n, (.3 if y == 1998 else .45) if n == FIRST.get(y) else 0)
        open(out, "w").write("\n".join(r) + "\n")
