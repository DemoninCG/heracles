#!/usr/bin/env python3
"""x64_selftest.py: build tests/x64_selftest.c, run it, disassemble the output with objdump (Intel syntax) and compare it, instruction by
instruction, with the expected text the test wrote. Also checks the label/jump forms. usage: python3 -I x64_selftest.py"""
import os, re, subprocess, sys, tempfile

here = os.path.dirname(os.path.abspath(__file__))
tmp = tempfile.mkdtemp(prefix="x64st_")
exe = os.path.join(tmp, "x64_selftest")
subprocess.check_call(["gcc", "-O1", "-Wall", "-Wextra", "-std=gnu11", "-o", exe, os.path.join(here, "x64_selftest.c")])
binf, expf = os.path.join(tmp, "out.bin"), os.path.join(tmp, "out.exp")
subprocess.check_call([exe, binf, expf])
dis = subprocess.check_output(["objdump", "-D", "-b", "binary", "-mi386:x86-64", "-M", "intel", binf], text=True)
got = []
for line in dis.splitlines():
    m = re.match(r"\s*[0-9a-f]+:\t((?:[0-9a-f]{2} )+)\s*\t?(.*)$", line)
    if not m:
        m2 = re.match(r"\s*[0-9a-f]+:\t((?:[0-9a-f]{2} )+)\s*$", line)   # continuation lines of long instructions
        continue
    text = re.sub(r"\s+", " ", m.group(2)).strip()
    if text:
        got.append(text)
exp = [re.sub(r"\s+", " ", l).strip() for l in open(expf).read().splitlines()]
bad = 0
if len(got) != len(exp):
    print(f"instruction count differs: expected {len(exp)}, objdump shows {len(got)}")
    bad += 1
for i, (e, g) in enumerate(zip(exp, got)):
    if e.lower() != g.lower():
        print(f"#{i}: expected '{e}' got '{g}'")
        bad += 1
        if bad > 30:
            break
print("x64_selftest: %s (%d forms)" % ("PASS" if not bad else "FAIL", len(exp)))
sys.exit(1 if bad else 0)
