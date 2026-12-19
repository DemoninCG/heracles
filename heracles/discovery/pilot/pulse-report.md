# D63 · Reconcile the fresh build records

The [original wrapper](pre-pulse-rebuild.py.txt), SHA-256
`2b594ad3615a0b2657525db5c000d9e50d0a2e2aa10104d368bfa74a96d563ef`,
completed the fresh D16 → D63 build, all three D63 programs and their
checks. Then the **report writer** stopped at line 52:
`AssertionError: discovery/pilot/joint/J.json`. No `rebuild.json` was
written. The D56 chain had completed in 210.489 s. D63 build, trace,
audit reported 5.709, 22.259, 21.197 s. The final elapsed time was lost.

The fresh audit referenced the actual fresh D32 build record. Original
and fresh J records hash to
`dd69652ff34ceeb582c8b2b79e7f817dd30ad7eca846bfabe82744890a6fbe61`
and `6ce78f5309603227d1b20bf3fc0d346a6e92ba327d672256a85065309cfb613f`.
Their only differences are **seconds** (7.400 vs 6.283) and **disk**
(timestamped HFS image). The same application, ELF, neural order and
all other fields matched. The wrapper expected changing references
to the fresh G, P and D records, but missed the direct J dependency.

Finish against the existing files, with no new builds, timings or
changes to the candidate, checks or gates. In place of skipping the
J reference, regenerate **every** wrapper hash in dependency order
from the original records, allowing only the fresh elapsed times and
verified whole-disk digests. Require each reconstructed record to
match the file exactly, including the D63 audit
`0a6d8d76410e01f1fe27af88c866d1fe12be1d7df36d522332b903893fb8844b`.
Check all eight production resource forks, sources, binaries, image
sizes and hashes in the fresh root. The D63 `--finish` mode is only
for this completed run; use a new destination to reproduce normally.

The first offline reconciliation stopped at `heracles/edge_build.py`
before recording anything: D28 keys its six inputs by basename.
Resolve those six names under `discovery/`, `pilot/` and `pilot/edges/`
as in the D28 builder. All 17 JSON byte streams reconstructed offline
independently of this path correction. First reconciler SHA-256
`ae6600f5bef1596ba26d7adb0b7fed4d4ebde4b41342ca7c4e0ba4f038f8bcc6`;
replace the basename special case through the digest check with
`assert digest(home/k)==h,(f,k)` to recover that version.
