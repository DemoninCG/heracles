# D46b · Distinguish a different program from a different build directory

After the [seal](footprint/seal.json)
`928790141c264e767ced2eab57906a5d9b3c4dc6a768f7d4debb58c8d24dad11`,
before any transfer search. The original `footprint_data.py transfer`
stopped at line 182 comparing the complete `builds` dictionaries.
No `observe` call, event or transfer record. Cost: one set of builds
and preflights, zero search counts. No additional requests. D46's three
initial `ModelNotFoundError` results stand as pass under the original
rule, even though later calls on the same IDs succeeded.

Diagnosis: a fresh ten-binary build matched every source, flag and
preflight, and the exact plain G and four compact binaries. Only the
five **audited** executable hashes differed. Built those five again
in another `TemporaryDirectory`. Each contains the absolute directory
six times, in assert filenames in `audit/engine/`: `proofcheck.h`,
`footprint_tree.h`, `footprint_check.h`, `orbit_tree.h`, `tt.c` and
`search.c`. After substituting just the directory, only file offsets
904–923 differed for each. `readelf -n` identified the 20-byte GNU
build ID. This is evidence from new builds; only the raw hash of the
original audit executable survives. Its normalized hash is unknown.

Require the same diagnosis before authorizing **one** transfer. Keep
the [original scripts](../footprint_data.py), [design](footprint/design.json)
and seal. Require exact design hashes for all five non-audit programs
and exact design source, option and preflight data throughout. Build
each audited binary twice under distinct directories; require byte
equality after replacing only those six directory strings and the
identified GNU note payload. Save both sets of raw hashes, offsets and
canonical hashes. Run the first set once. Compare its answers with the
independent non-audit builds and apply all original checks, prices,
selections and gates. Stop on any other difference.
