# Reproduce the Heracles discovery experiments

Use the **working tree** containing the repaired engine, `heracles/trials/`
and `heracles/discovery/` together. A checkout of old master is a different
engine. Run below from the repository root, with Python assertions on.
[`README.md`](README.md) is the decision log. Each numbered lock in
[`pilot/`](pilot/) states the intended experiment. JSON files are results,
not instructions for new model calls. Most writers deliberately use
exclusive creation.

## Offline checks first

Tested on x86-64 Linux with GCC 14.2.1, Python 3.12.10, NumPy 2.5.4,
SciPy 1.18.1 and `chess` 1.11.2. D31 additionally calls `/usr/bin/python3`
with NetworkX 3.7 for independent blossom verification. The local Python with chess and SciPy is
`/home/corban/chessmaster/.venv/bin/python`; change `PY` to an equivalent
environment elsewhere. Historical packet reconstruction requires the Git
objects below, not a network connection. No sign-in, PGN, ROM, checkpoint,
teacher executable or previous `build/` tree is needed for these checks.

```sh
PY=/home/corban/chessmaster/.venv/bin/python
D=heracles/discovery
P=$D/pilot
sha256sum -c --quiet heracles/trials/golden/sources.sha256
"$PY" "$D/ledger.py"
"$PY" "$D/audit.py"
"$PY" "$D/score.py" "$P/routes" "$P/gemini"
"$PY" "$D/choose.py" score "$P/choices"
"$PY" "$D/attack_route.py" score
"$PY" "$D/price.py" "$P/price"
"$PY" "$D/calibrate.py"
"$PY" "$D/clock_score.py" control
"$PY" "$D/clock_score.py" match
"$PY" "$D/owner.py"
"$PY" "$D/tail.py" result
"$PY" "$D/tail_check.py"
"$PY" "$D/capacity_score.py"
"$PY" "$D/island_score.py"
"$PY" "$D/recovery_route.py"
"$PY" "$D/recovery_data.py"
"$PY" "$D/recovery_score.py"
"$PY" "$D/cash.py"
"$PY" "$D/reply_score.py"
"$PY" "$D/edge_data.py"
"$PY" "$D/edge_write.py"
"$PY" "$D/edge_result.py"
"$PY" "$D/benchmark_score.py"
"$PY" "$D/cross.py"
"$PY" "$D/lane_solve.py"
"$PY" "$D/joint_result.py"
"$PY" "$D/joint_result.py" proof
"$PY" "$D/scout_score.py"
"$PY" "$D/rung_score.py"
"$PY" "$D/bridge.py"
"$PY" "$D/loom_result.py"
"$PY" "$D/spool_time.py"
"$PY" "$D/weft_score.py"
"$PY" "$D/parcel_result.py"
"$PY" "$D/threshold_write.py"
"$PY" "$D/threshold_wire.py"
"$PY" "$D/threshold_result.py"
"$PY" "$D/orbit_keys.py"
"$PY" "$D/orbit_score.py"
"$PY" "$D/wake_score.py"
"$PY" "$D/tempo_score.py"
"$PY" "$D/echo_boot.py"
"$PY" "$D/echo_resume.py"
"$PY" "$D/echo_score.py"
"$PY" "$D/split_score.py"
"$PY" "$D/footprint_resume.py"
"$PY" "$D/stride.py"
"$PY" "$D/bargain_write.py"
"$PY" "$D/bargain.py"
"$PY" "$D/balance_result.py"
"$PY" "$D/stairs.py"
"$PY" "$D/pace_score.py"
"$PY" "$D/tariff_score.py"
"$PY" "$D/inherit_score.py"
"$PY" "$D/relay_score.py"
"$PY" "$D/stamp_write.py"
"$PY" "$D/stamp_resume.py"
"$PY" "$D/imprint_result.py"
"$PY" "$D/postage_score.py"
"$PY" "$D/spill_score.py"
"$PY" "$D/dividend_score.py"
"$PY" "$D/forecast_score.py"
"$PY" "$D/residue_score.py"
"$PY" "$D/dial.py"
"$PY" "$D/pulse_result.py"
PYTHONPATH="$D" "$PY" - <<'PY'
import combined as c
r = c.result()
assert r == c.load(c.PILOT/'combined-result.json') and r['pass']
for k,v in r['suites'].items():
    print(k, v)
PY
```

`ledger.py` checks the printed costs independently by counting raw
request records across the archive. It also checks that each portable
digest in the identity table below has an actual file in `pilot/`. With
the original local build tree, `ledger.py --builds` additionally hashes
the 23 build objects including unpadded application resource forks.
This inventory complements the experiment-specific checks below.

`audit.py` checks **21** request manifests, reconstructs prompts and legal
decision states, recomputes serialized request hashes, verifies the D10
and D19 nominations and counts **253** attempts including D55. D25,
D27, D39 and D46 use separate `routes.plan` files; `recovery_route.py`,
`reply_score.py`, `parcel_route.py` and `footprint_route.py` regenerate
the menus, reconstruct 12 requests each and verify their respective
seals. D60's `forecast_score.py` and D62's `dial.py` verify their four
`writers.plan` requests each, bringing the total to **309**. D14b's carried
QS is not a second request. `audit.py` applies `pre-ports.diff`, `pre-visibility.diff`,
then `pre-extension.diff` in a temporary copy and requires each manifest
to match a coherent set of source hashes. Those files restore older
versions of `layouts.py`, `history.py` and `round.py` for audit, **not**
for building the latest package. `pre-domain.diff` independently restores
the failed D15 checker. To check those two old hashes:

```sh
PYTHONPATH="$D" "$PY" - <<'PY'
import shutil, subprocess, tempfile
from pathlib import Path
from field import HERE, PILOT, load, digest
with tempfile.TemporaryDirectory() as tmp:
    old = load(PILOT/'partition-check.json')['files']
    for f in old:
        shutil.copyfile(HERE/f, Path(tmp)/f)
    subprocess.run(['git','apply','--unidiff-zero','-p0',PILOT/'pre-domain.diff'],
                   cwd=tmp, check=True)
    assert all(digest(Path(tmp)/f)==v for f,v in old.items())
PY
```

These checks replay *stored* replies, not a stochastic service. `score`
uses the two actual permutations, not a fresh menu. A service can change
behind an ID. Requests, elapsed seconds, reported API metadata, raw text,
reviewer marks and operator decisions have different evidential status.
For a blind regrade start from the packets and `review/*txt` before
looking at mappings, builds or [operator decisions](pilot/adjudication.md).
`price.py` without a worker count and `calibrate.py` without arguments
re-score stored labels. `clock_score.py` checks compressed ledgers, pair
order, legality, referee, every debit and period boundary, and redoes the
statistics. The *host search replay* was a separate step inside `timed.py`.

## Build the selected disk in a new root

Follow [toolchain setup and input digests](../trials/README.md#toolchain-and-machine).
The pinned Retro68 image uses Podman; set `SYS6_BASE` to the 819,200-byte
System 6 base. Supply `./maxplus` and the ROM at `ROM_DEFAULT` in
[`mac_driver.py`](../match/mac_driver.py). Keep `AUTOLAUNCH=1`. Do not
edit frozen files to relocate a tool. The wrapper copies only the 78
handoff files, their hash list, discovery code and necessary earlier
inputs. It links the local emulator into the new root. Pick a **nonexistent**
destination. No model calls or games. For the **D63 countdown disk**:

```sh
P63=/tmp/opencode/my-pulse-rebuild
"$PY" "$D/pulse_rebuild.py" "$P63"
sha256sum "$P63/heracles/build/push/d63-D/mac.dsk"
```

This repeats the D56 chain below, builds D on top of P and checks
the host logical streams, guest counter states, linked code, live
tables and short timings. Compare the **application** resource fork
hash below. Whole-disk hashes include HFS timestamps. The tested
image here is `heracles/build/push/d63-D/mac.dsk`. Our fresh image was
`d0110c63b29cd8aa204a7cc181cee737c6d5b49d04cf7ce989d74197ef603104`.
The [reporting incident](pilot/pulse-report.md) describes the completed
rebuild and offline reconciliation. Do not use `--finish` for new runs.
For just the earlier **D56 disk**:

```sh
P56=/tmp/opencode/my-imprint-rebuild
"$PY" "$D/imprint_rebuild.py" "$P56"
sha256sum "$P56/heracles/build/push/d56-P/mac.dsk"
```

The wrapper repeats the D49 chain below, then checks P's production
and both diagnostic applications, 25,600 writer cases, nine live table
snapshots, linked instructions, boot and short timings. Our fresh-root
whole image hashed to
`3b6f1a30ea0dd3ee7d8c340eea70f62c037e9bb53a9f39ab333316b87916dfc6`.
Use the **application** hash in the table for cross-build comparison;
the HFS image includes timestamps. The tested production disk here is
`heracles/build/push/d56-P/mac.dsk`. For the earlier **D49 disk**:

```sh
Y=/tmp/opencode/my-balance-rebuild
"$PY" "$D/balance_rebuild.py" "$Y"
sha256sum "$Y/heracles/build/push/d49-Y/mac.dsk"
```

This repeats the full D40 chain below and builds the selected D49 arm
from that G. It compares the Y production and two diagnostic applications,
linked exchange and gateway, physical checks, 60,750 guest exchanges and
nine short timings. The successful rebuilt whole image was
`df880acdee4bfd47c21216e19bbdd83d4ffacdc32a3287d1cedae11a012099db`.
Use the application hash below for comparison across builds. For just
the earlier **D40 disk**:

```sh
G=/tmp/opencode/my-threshold-rebuild
"$PY" "$D/threshold_rebuild.py" "$G"
sha256sum "$G/heracles/build/push/d40-G/mac.dsk"
```

This rebuilds D16 → Q → J → D37 → G from the pinned inputs. It checks
the application and diagnostic, all three chronological streams, linked
gateway, boot and short timings. No `--record` for a reproduction.
The successful fresh-root G image was
`bace1cb52a4ce150e71565aa6756dba80bac2ed86c48a9466250d6111cc6124b`.
Whole-image hashes may vary; compare the application below.

For the earlier **D32 disk** alone:

```sh
J=/tmp/opencode/my-joint-rebuild
"$PY" "$D/joint_rebuild.py" "$J"
sha256sum "$J/heracles/build/push/d32-J/mac.dsk"
```

This rebuilds D16, D28-Q and D32-J in order, checks all three resource
forks, and repeats the inverse, linked readout proof, boot, short search
and live update checks for J. The original D31 nomination is an input.
Fresh-root test passed; rebuilt whole J image
`24e2c556a5f771cbf0a0df022619a7f4676f13197e74f68acb0b63ab9f46d234`.

For the **D37 memory disk** in another new root:

```sh
SP=/tmp/opencode/my-spool-rebuild
"$PY" "$D/spool_rebuild.py" "$SP"
sha256sum "$SP/heracles/build/push/d37-P/mac.dsk"
```

This repeats the chain through J, then checks the D36 layout, builds
the packed disk and diagnostic, and compares application, linked kernels,
boot bytes, fault panel, normal and fallback updates and patterned-tail
submissions. Tested fresh image
`67486feb5d4ffb5ad59948c10a9b2ad53a98ec994161df9abbdcafaa49a92178`.

For the D28 parent alone:

```sh
E=/tmp/opencode/my-edge-rebuild
"$PY" "$D/edge_rebuild.py" "$E"
sha256sum "$E/heracles/build/push/d28-Q/mac.dsk"
```

This builds D16 from source, then Q and a separate Q diagnostic disk.
It checks the application resource forks, nine submissions and ticks,
clean boot tables, linked transaction and interpreter probes with and
without the bank. It needs the original *records* of D16's longer
measurements and the D28 solve, prompts and replies. It reconstructs the
design and the request seal offline. A clean-root run reproduced all
these checks; rebuilt whole disk
`890b2b6295d4f40fe82749525625b8ac82c1d89a6bf950495b24f1bde4f28d3a`.

To reconstruct the D16 parent with its full tests in **another** root:

```sh
R=/tmp/opencode/my-heracles-rebuild
"$PY" "$D/replicate.py" "$R" --check
sha256sum "$R/heracles/build/push/d16-all/mac.dsk"
```

Omit `--check` for just the build, linked code, short bench and boot data.
With it, also rebuild SprintAD, compare the C and guest move transitions,
exercise the partition with allocation and forced fallback, run all
handoff checks, 203 submissions on each core, the 96-position transfer
workload and the D16 decision. Look under `$R/heracles/discovery/pilot/`.
The earlier D11, W2 and reference measurements are comparison inputs.
The wrapper requires the *same* application, read-back data, linked
kernels, results and timing gate. HFS metadata and MacBinary dates can
change the full image hash. `handoff.application` hashes the entire
unpadded resource fork, not the timestamped wrapper.

| Identity | SHA-256 of the actual tested object |
|---|---|
| D16 application | `a13aa75849b86343eb719eb22baf99590c63992e5caca6045acb1852f7bd2331` |
| D16 boot disk | `7cd3d3cdd720b12a3a1d496c65e38db900d8f5f193edddb2f57ad128abc6720c` |
| D03 SprintAD boot disk | `88bdef1b92727c851b7043fc0abfcd90be4893524f3b8d19c54c4f0059359f25` |
| D17 panel | `c2f5054c767e9eb2a00dc6c2091f50921844a4e3df19f80280e21a9584037750` |
| D17 match ledger, compressed | `f5ab34abb92eab15c3fcb8b0d3af28a37de5c454efd00aa52100478ca2794790` |
| D21 projected header | `0fe58c5e0508388c01d38145a932efe7b365bd543627e44a428dff4594790771` |
| D21 CA application (test fixture) | `6fc99e1d9840c4bae6d362e31befeba863777f1d713bbf15df8df76c3ffc1113` |
| D21 CA boot disk | `5a8befac821dd8db2bd820cbaecc8f000d02a9f0d6a16200683ec2aecff24000` |
| D23 result | `4f1207f51f789a4ab2d2c152d57894165ccbf58ce3052d0c1a1cb5fea3812ec2` |
| D24 result | `03eccce4eaad0a6484a9ea7fee7e99765da999156b1ce127c867bd6458817d25` |
| D25 result | `8055452d6a2f0b3d0760d42419787fbfc7db9a0ab3b8ab3dd3906dbc9e4d5f26` |
| D26 panel | `5061fa4c58236a80a00aa2fcd52054614b5f787096fcc6cae460756610d703e4` |
| D26 result | `7b617756efc641c37fe0c065a086c5462e369a959994ddcd9e95b3c20ff37ce5` |
| D27 design events | `afa91867b42a0144436dc6e67f5b521cf57771170bca43369d66daa8a1448ffd` |
| D27 seal | `86d5bf6be1d5108bf59cb454a8bc1be4f8149e8dfee9b01ba69590d630c61436` |
| D27 transfer events | `a0b8d85355ee332d0530419d4af38d1ed455f16e5abdf300e3ed435314c319cf` |
| D27 result | `408ea3a26109701215a622a5d7147f01c5c7fd6aefd88dc83db5f43295ee479e` |
| D28 traffic | `929f66a67e5a3f86c917979a213209f979c1829d8504f7a2e3f594b0b7cc769e` |
| D28 solve | `a4bf907726b1d76f449aeb944f729852ec3636db6aac73adde66e62024452c21` |
| D28 request seal | `6bb29ced20ee2c51d9820b5208edb1db2a6246066b9b0944c7ca733c8dcd4183` |
| D28 nomination | `7c1ba0d78e8aa23c947900de60266fd934a5c2744dc7c3afaa7e8fac65ac0824` |
| D28 result | `fb89aaaa2754c68f0ce78ffdff7cd3cee4c515aba02d62680a02e9211eb5ba46` |
| D28 Q application | `d9589d967a9b61119d76edf2c5df85e2d1f3af16d33a53e3da8c132fda96da41` |
| D28 Q boot disk | `a830a202aef120bd5c416e86056ce5869849fa571690425845e358fa2dcb3ab4` |
| D29 benchmark S disk | `cea59c16aad7e2df7e32fd193b2089cdab7d1d2b8cf9cefc78ddd4e83a3ce2da` |
| D29 panel | `964ffa23f92ae151498ad0f2a8cb25fd2cde4b122d3171c2dd24779addf8d1b1` |
| D29 Q ledger, compressed | `1d10d7f761ea516b218343593a831bcd1c1a1f48bd2a08490ff30cfea2a85df9` |
| D29 R ledger, compressed | `bd6a214e23fd50f09efd76ca827ca997fe3c66aa2faa432832f693fc03a1b1aa` |
| D29 result | `fd229e6969aeb5281238a479d591c417eb8eb60bb9a635425975761253bd4aa4` |
| D30 result | `f67484adf75be29770bb8691dbfdb166e26029bd05636c719dc418753f7876a8` |
| D31 design | `c2b5cf4b92a3d47817963dfc7cdc2c18ba2b2ae6f0ba7a7c33f06624424c2ced` |
| D31 nomination | `5447b56dd14fa72debe459b699e7eef482eafae96c4089b0f1994ecfcf2e7969` |
| D31 checks | `d4ec071ce0292a6c5ff958a6f4686f06ee34c82472b1f5b57228429e199319f6` |
| D31 result | `017378ca61a8faccd2b728f7b8cdc94bb77b34d96c0d72a9268b3b3c740f8ec5` |
| D32 J header | `cdb596dbee08ee59b452f49c1a29a15f06468c5cb095c113318fc051a5515deb` |
| D32 J application | `27706856e7d29600403d1921e9e6f6511a78d7bf030a3ce1771f163de497ad47` |
| D32 J boot disk | `355899bf7d133f4563b886e67246f927712f016d4108699805ee27b03c28ad27` |
| D32 J audit | `22a415f6a58e56d247bd96cb2be96ca6a72db3d3b9f06c01ba5fc469a3219db9` |
| D32 result | `0b83464b5fb1db990d6a9f9ce482cdcc71def2839a3efdbe2b1ae7d28f761a0a` |
| D33 design events | `1f48cb202dd17af342026fdf915d6c23d0e2a3ddb2b0fe98b5a2c5ed0deaf1fd` |
| D33 seal | `b1c893c10c009809252962268eeb3f33c3e3353fe35e7e2eff178bee2be2ea72` |
| D33 transfer events | `9ef3c083bda521ab286494bb03abdf61e87f82927fd8405d9f56de67faa1b396` |
| D33 result | `ef31e12e737839bfe3f8ff56c8d44beff3d0dfa2ed9e1ce32d9b54d2485ca65d` |
| D34 design events | `337cc757981b958ed6a52ca37e9cad8aabb741f7d2007700e7c65f000157807a` |
| D34 seal | `a7a6ff9f218ebd62034255a9eb41ddd21d274611b764a7db09fe9db73d177427` |
| D34 transfer events | `0b9803a167fd66a01a4e27f49997a13d7e892605c6b1a3ad1e89b76798e000f4` |
| D34 result | `a8bbe919e76480a682c0baa4627ee8db1e6b5755839022b7131b8a357bce7d80` |
| D35 ordinary events | `d5794f5606b0c2954d66966c33a94e01b6f25fc3ec5ac656c3e8c9b6128e52e1` |
| D35 late events | `07cac2042077f3cffad5e21c75126f9c1ceb6050a42a5c1651a77a4e03ce434f` |
| D35b seal | `1af01bd9d2e26f570e4b542b674db506cc613b9379e4c4dc7b81b7171696466a` |
| D35b second events | `2e467c5905cd2f2776a0b958350a846b1e10d3833ae0eba2a5acab479e062d86` |
| D35b result | `66d3bee23c9e504962d6cbba65425d16f2d9585d3f5d78735e0b2457c15c9a55` |
| D36 author inventory | `6f58d6770429d434e9e25c436c601c252a5a353a4a96df5b5a8850530db4badc` |
| D36 seal | `4280e8d49ff6a23b34cd59188cc78f3f6bf9e38ba514a076af7411f947ae912e` |
| D36 layout and decision | `dd9373fce4a698963201eb56a438b448e9f05a4f41bbec24002f87aacf4fdfed` |
| D37 P application | `8ef83d71f17fcc190872723c68f748931125d1d2e83d47d768c0f81c91866ac8` |
| D37 P boot disk | `f48856dc5ad65b5e6dbbc0d54df6ff36d54ee61956a080fe62874368050971d2` |
| D37 P audit | `62057f40496f33d939a764ad17fc993941c28c9a955f1c10ed532bcc62c3f4f9` |
| D37 result | `b8edd4b46d3b82181441e90cab61564154d643fbce17ef576d94d79ac1d1baa9` |
| D38 ordinary events | `93cc682fda0e05ab2db140877a6aaf16e76f092c0873b589ab11b0d068463cfa` |
| D38 late events | `f5920b0d0169e3ff0efbe07d967372e557e8c71cf8b245b1d34f8504c1fea4fe` |
| D38b seal | `dacbb8b6dc1dd7dc08bab242b128b9f23ab9bf0d08ad267249b8061b2672061e` |
| D38b second events | `6a1fc1e0f156975d35d1d34b19dba2ae2da969157dc65bc14d54427f2473b020` |
| D38b result | `a4bce376eea23880b3e93c55ea24de9fdc368ebed91e08f72fcbcca52eee86b2` |
| D39 B trace | `dda329fb1a8432c380be701edb08d5b88f5cb44eee07e3fd44bd7862414f4dac` |
| D39 P audit | `f81bfd6dcd9a09da856b2062ae5ca9d0d8ad70b618bf9648c0b915f6e28c48b2` |
| D39 seal | `1b16f029afc5887bdebb02a705b503f1eedea3060970ee17be88bb5738756f61` |
| D39 P JIT | `32796c8b44310ea72a46f2a16188c92ef886b84d6a76c98f206ee85348cc212a` |
| D39 nomination | `19323eba77f3d11013990d4ae55a81baae373214ae04fbf6078fdf2a51c96d06` |
| D39 result | `82ee0729954bf84f73f90f7b8d3b0f2c3f567b6df1fe5b3956bc434afcf94e20` |
| D40 lock | `47c7b519455c908eabaac121a4237837015aca777d6a70798784b430be20506b` |
| D40 calls | `80b0ad5ab19ad738333b0ab65439de8598d9ee70ca27b9f302d5aec4a7768fdc` |
| D40 layouts | `346b66488bbe1d5a8bb8247c7448580ad25f326fb9d736aff0d9ba946ec4b340` |
| D40 G trace | `939a7091870c5172eeff08a6de58f09612bc83e4049e37e1e070943cc8f23220` |
| D40 G audit | `9c5068d54139b0ae6359a182dd50eb948396938f8349319665812eafb5096c38` |
| D40 seal | `ef1a3977198d2adf173b1dafb5ef3b078fa74a2c8ad86286c27917c19ff9b8b9` |
| D40 G JIT | `57e711b26c1f205b457860bf52e618d7eb0d52a94a570f6345c1f31c262f447a` |
| D40 nomination | `da5d1566d5a7473608c64bbd1f0bc694f47e64a3615a0902e09ddc3cd8832e10` |
| D40 G interpreter | `756f1dbdb39f5b24ba1f27728608a2f42ae3b15704f780bc3d2b6dbd051c719c` |
| D40 rebuild | `794ceafa53def5a4f8e3d4ef878167b8f38bc3c4e0cc375b2739c85c17fbd1cd` |
| D40 result | `7c768ce6259f2e11d945350fc516e1946ca525c28aeca25d84847afb27f7e514` |
| D40 G application | `9f52b06320ce5abe1970e70fdf64538041fe93fd51300bb8f2fc0c43d7456e21` |
| D40 G boot disk | `1f3ec9ac0015dd71b65cc0370782baa70498985727faaab5488eaa0dc7736c9e` |
| D41 lock | `80871086ec1628b8aa0bd96692faf0bf438b0e45929ddd48212ebffc62beca3b` |
| D41 transition audit | `c406720abafa4a17b5b9f28c896343db5e3194a2c4532da648d507780399fd5a` |
| D41 ordinary events | `272572507c01e294fb79dd81a72d948507ec4f2f6c89b6d0918a254e80bde69d` |
| D41 late events | `0d08581ca7cb2012a963c8e582b653c595d8ffb4accee91441b8c1b50f9e3142` |
| D41 seal | `6b4e1d6bf599d5d275a53bfc66e71ebbac3ce48468452412579045d8b32fff92` |
| D41 second events | `48fe427662c45bf61df4aae0ce6a7c3860d8cc3b19fb2e0eb7005f51703094b7` |
| D41 result | `a6679925349457b9aaede5b022783ca6d1113a9ec07c1715665aa5444f27567d` |
| D42 lock | `7fd85ea44ff1d7a677df33a09d49df922e345e46d476217a5fe6ab959ecd676e` |
| D42 launcher note | `2b54b57a9d13da62da9c4b5c69abb26ad5561dfb533fbd4edf5919877412e0e6` |
| D42 baseline | `d7ff52bd41422c9bcb9551c92ca6d2a9555c440a9a73065638e0b7443dabc1ec` |
| D42 review seal | `2e736fe1c4c4690f59dea1c76e8c84cf92b08970090f77357fc434161197d0ec` |
| D42 active pair | `c67aeeeb1d5a414a400646a2b4b18acadc6c4ecee5f236ff637974a9258c2942` |
| D42 result | `7c2d3279d9b7a821375ce989ac45125f92ff3975276aaebd6b4d6b2056d311c5` |
| D43 lock | `219f411a3d2d2f3b265e1b2be7b2630a44f7b518c16366089f8ba38173fb8913` |
| D43 panel | `f14ffd78496cdb0fda4fe2e91a8fe023b04f7cdb7fbf049a2378a741b4130438` |
| D43 G bill | `0a70e73f2102f22b57c905efed7b74174c1a3a5a84f5262ece459c277837e185` |
| D43 G ledger, compressed | `ad4b2765bd926b6c31007bc175c36e01496761a3a502c0e6235c8ffad9563f82` |
| D43 R bill | `41e3399b2cbf4fed8263443ef787512f6fe41914ca125ceaf360c496bdc9c089` |
| D43 R ledger, compressed | `c96758a7c390806dd0ee5b6fe7eccc70f6d7d0c0bc416289519f9c697f15a537` |
| D43 result | `ec36bfde51cb45c4f2b5df8400580d96c8f15b1cdb30b44e9ca568785f8edf6c` |
| D44 lock | `b89fb59d4c256b5965edaa44183bfd5232b4494a13bb403953e3569419611fc2` |
| D44 strict G | `9f11205faa62a3791d7416efbdde798b40da760df905330e07e0f470dd3390de` |
| D44 strict W | `4b1e5be18489ed36c0c993172c10210c82dc4391f6a016449fe97b1a63fe9770` |
| D44 MAME G | `5a3b3e2b16b4bdce5acdfbf8de906fa17c176cc01bd6289f549bfc99e0802c21` |
| D44 failed W launch | `6b93748aca3713057e5686c26215b3eb4d04ce9ec12a4a39686393fd6b602c96` |
| D44b locator lock | `c577c1a789e9b99c4988a13285db0df0c8eb778862e69b25b86977de99642214` |
| D44b passive trace | `baccb631d68a016e3cb9db3556eaf3122ffa50fcb33cc7b16c279c6e425c7be8` |
| D44b MAME W | `98d2abd6d76599e464bfc8823aef370e4bbb044efecf15f20810f2fcbcaae528` |
| D44 charge correction | `4baec75d82437c0e1a825d95f2e087d87eaa1114ac974509743d1e9d8a754ed2` |
| D44 result | `1afbbe4faa22fda4b24b3ea18f6995437c073ea1e3a7f13976526fefaf17a6ae` |
| D45 lock | `f0429db20d3be9418af57cec22330f56a63c5c30a2529e226315975823f40d0e` |
| D45 sample | `1ad7503e73898b8a434202ba1ce0de517bef96af72bc43f7283f1571e71e268d` |
| D45 design | `a289c01024a8b02b1230fb8bd12daac3b38575d92db2ae1a4fcb77e6458ad3e7` |
| D45 seal | `2f894891ed786ee80d42a47eece506c5f3dbf26fd7cff05df4ceb50a2d1dae6d` |
| D45 transfer | `64da8919598d107afa189357372f42241177d5a00d0e43fd70433bdb2de390cc` |
| D45 result | `0a48866e21f6bafa9945d825900b7e655e4b7a34361afee61dde851833d9dc09` |
| D46 lock | `dac5bbdbb85f9e8fe39e68326c8584ed23b9194ce998c20371bda03cb31699ab` |
| D46 panel | `858c7d7a95853e1d29f9370207054dc1f8ff3d077201d60cb41f8720a1fb47d6` |
| D46 design | `70142f2b080f332bd1606da8e235be4e6114bd2dd082b197e6e198b885b08ae9` |
| D46 routing plan | `ff43aafd9757539da40323d0786ba75fdbe5742be1989de2607e2e430b815bad` |
| D46 seal | `928790141c264e767ced2eab57906a5d9b3c4dc6a768f7d4debb58c8d24dad11` |
| D46b build correction | `d6a73bc5f5e26b1adc9394f2921dece135e61544e09e52bd62c7dde5072c95a9` |
| D46b transfer builds | `48d38721a0712215f4744ba592ccb923bde8bbf29d66c7cb0ea7e6a4ac228857` |
| D46b transfer | `9384a979a00a120a827b4c281305397f247e37b7626587bcb9bdea20bbcb78e0` |
| D46 result | `cc4a70b9932d57e67bdeb42c6c2070f8bc337014206fedaca3878ce6c609dada` |
| D47 lock | `39ad04ade474b507433333389650e0e61f9f468c07f77859b469ed48e73d1b63` |
| D47 baseline | `a8841df47182c2f5fbb37e249a2182c5be3e99e86952a934eae846f9811379a5` |
| D47 review seal | `931a27ac6faf65b6fb4f8799cbdeb04fb7d102e34abc10e939172a75b6fceec2` |
| D47 active pair | `ae0b458c9170e12d68842d924ebb538f406827e1dafa1799b24ea6e1b890d5df` |
| D47 result | `c583b27aa909b69d9543d7fa22e905b2aa718875ced4309ed6816175599368b1` |
| D48 lock | `423314ef7f0d67fced40b7373b361e0ce2b5892759f405a45eb9f52b10ed140f` |
| D48 calls | `d103dab270df54c5ca042c144a54493c663e0273b38345ece5b2056496bb1963` |
| D48 marks | `b963ef9757e4ae5198e3f2a2dd8a3f712e7826fe3c593954a95e19c26f62fb2c` |
| D48 extraction | `66ef30ef71c9685a0b45b658d9a03c60062c8dd339c107eed798f4253ad8ad16` |
| D48 observations | `36af6ec51a69334c26e7e067d2787247c6e73ebb4bf7d63cb243908ff409d80e` |
| D48 result | `71550a52bd02f384607aa56aa608e73f17cf29907e6ecdb4ec50f8586f238307` |
| D49 lock | `34f2910e1c7a2999dea9e8306da9d514da047b90002002ee248f6a0981b882b3` |
| D49 Y build | `da123d0824b67734b607becf4318670c955104aa19b012f18c25fc224f34cfcf` |
| D49 Y audit | `d8196b1c98ecf7cc5f2d5a6dae8129f6bae9e95a706ee60d98160844960c416e` |
| D49 seal | `fb13d83be984d0b1e6e9eed27fe32be45c9d99085dc012361fe933c44de3a1a2` |
| D49 Y handoff | `4efb150811d7644a77a547d4941381e6df899b3f094987c48a42a54401e7606e` |
| D49 Y JIT | `7f2578af255acf1618675b47b5b83ee818317ae417fe0529a47c0cdc14b69b45` |
| D49 nomination | `c4814cb0a2d8ed743e1cb437ac0875396ad29c4dba068f082d7d8fe62c684934` |
| D49 Y interpreter | `6fa54c3eeb6b1e07f224eeb30c7ed5c2585e35496eaef3f981da62d557d38670` |
| D49 rebuild | `e7538ad18843fc02ef73f0d2b12694942363aeaa6510d41af6732f921409786c` |
| D49 result | `402586243fc1012515162db8e2c8c334e29f67bb0077c68fd9146ec1b07e9dab` |
| D49 Y application | `e0dbf520c7d57567b4570178d57d9c1cc3ee1ec55f54394c869cca459c87044b` |
| D49 Y boot disk | `020d49d691216410ef5d6ee700ebdabeeaef6e5a27670ca50768c7b47ac837d9` |
| D50 lock | `c8631b645baababdafbae803c97ce418edb497826807a828e78d943e89b8160a` |
| D50 result | `9efddf8ece014aaa8de5906f623f78d01fbed89ae866daff60418029b258edc0` |
| D51 lock | `e9e56296e9d76bf113bdafec9ffed177b8e54183533b7dea0e816516e4574d1a` |
| D51 panel | `b0e2a9624eadbaa438c84c3efbc0aa6457aa20bc6b145a5188b2175dca99ba04` |
| D51 Y bill | `bfc70cc2ef7a7fcb442f2409f94f00aed328e0e7a4892f66398f3dd3d0d5b3fb` |
| D51 Y ledger, compressed | `6f1f2037d5c6f30bb390ea26338fbd7d8afb881fff8cbb6411e933f9c0f6f1fb` |
| D51 R bill | `3342e33e1c9b9e2b7c6ed5eb9bb7460a79593f4327089b3c11a1ade320a657e2` |
| D51 R ledger, compressed | `9c73c5130d0f50477fdf732bd5005051145a8c5826283141b27af9f30e924050` |
| D51 result | `462377b65bc04b9db22eeee0645170c1015cbeda407cb0d2e1e0d1d454dd161a` |
| D52 lock | `c55a85b7a64ee855be2049c54f8e71e43d2b5d34a731a522fa6d3da5dfb99534` |
| D52 predictions | `708ea9138a9485de6333bec58e30eeda41982efb27de8b8503f564e0f9de5b4c` |
| D52 strict Y | `f25aad703931b14c96650cab9479e6d2326d2b41a40ef2eef2b7dd1a2b711866` |
| D52 MAME Y | `f38ea75c5fa125c2490130240706bdd1c889d4281af359ca799021673165f19b` |
| D52 result | `1f3e925f92c03c02ccb0af4c986ebdb18d16c3b424da465034e557e3281b5485` |
| D53 lock | `8854d2995ad29bf2cd84f31d1c1715e9e3bc2417b6a603486fd8417cfafbefc2` |
| D53 capture | `fb4426f482f1f4aed16efa70cd5fb017a6997b4e4229317320d4d12d7257ac16` |
| D53 search lines, compressed | `70df38940f36ac5c5d992b847c4b89e10980c9cd193e8e2ff292f9ffd9352c4c` |
| D53 result | `94efc83c1010a0dd50f26ba4fe396695b70437c45806771f80820a7ad7b425d2` |
| D54 lock | `b20e13f11ddd6ac16f3e049b77c345f62d718fca85fa2af29c6ab251b2f335e2` |
| D54 collection | `7a5ba0e77f35d1308d6dad65c86e43937c8d1504b03aa643f31c9ef6312247ff` |
| D54 sparse pack | `0f136948640310aa929fcc52be912df9619baafd866e45287e0580d39bb62b67` |
| D54 replay | `41616c59e01803e73f6700bfb05004181f09c6c2dd4735a361a82ef8c4202bda` |
| D54 plain endpoints | `69a76d7bd968680f6e1480ccf419afbad6e09dcd81889719831c7e2e71ace0f5` |
| D54 result | `635b90f5581f2caad589d5d4a83c2d94df91e69cfea3613ba8b31d322968e2b8` |
| D55 lock | `25bdb42933beb91803dfdc57d7ccc2a616a39d01f7cac6fa2ef1f55801b2934a` |
| D55 author seal | `294d265d8596264b664037a048a54ef0ec308c42bf8083462c1b7b9d20b58544` |
| D55 marks | `cc9dd81277f5d9caed8224d13445ebc2ee4c6ecf1738f80253e29150bcad2925` |
| D55 first batch | `cdece97103210f3e2530a57e0ff9c3bf72a3983b33faface10149550fdc6307f` |
| D55b restart lock | `2584ca619303ac3a79633a4ccf1b715771446628e8b66607ea26a33058afcc7b` |
| D55b corrected capture | `2c626d2c7689960089b690cce0f58ec42f0492a67a1c4ec8f3a01496d82dc8ba` |
| D55 result | `6b370a92502bedd652087fdd617cddb07017193f755fb5cbf9a88f36c99f1b29` |
| D56 lock | `877f4564413bda25ee28d0f19b5ef064beeec37e6df8e66caf6d5c8570afcdca` |
| D56 reader correction | `220a3b0a7839b98d257203d4927bd718982f165ab89cc83f333bb17d42eb5964` |
| D56 P build | `0188e9fe80949e8d742774606e3aeb0da96bed6c07ef405e1f5ac6f08bfeef91` |
| D56 P audit | `05c8761b7de6252b6dcb892105738da88823a8ef443937991ebdcb1a6a2de161` |
| D56 selection seal | `ed56e051fa1f7b5dd85fbc2206573e97ac631fe0b81a7a46996f18dab40fce03` |
| D56 P handoff | `5d6834d080f60a9fe5eea3cad1600aefacf9e4fe7bec249abc3b271bd7d82eac` |
| D56 P JIT | `b46fc1b1f42afbaa89bed45bbb3100d5b039f743a1e1c3dae709a83977dfa90d` |
| D56 nomination | `5ac42b30882a35f3f00640670d333512fb8b394f3a80ded392f6fb119eea4a8d` |
| D56 P interpreter | `dbdedb290a6980ca1d5b55b75a0c4add4f9238134af2764a45a3c8ebdf22df50` |
| D56 rebuild | `24c7df28a1bd471fb8df5b6772d4cbc0a6bb7b8cd45caffd7435ced9c25c2ddd` |
| D56 result | `f882476abc00370f24d8de7c9d6e8488cf05b234c2a3c14a4e7ef22a03e6bd39` |
| D56 P source manifest | `f8d28995a82791c487be1c529c57935daac9abe5302c4e80ca66b55924ab70e5` |
| D56 P application | `85d07a6d349adaeb9e9c5fef73beddeb8e35c106cc4640134cd0b2b46cc81281` |
| D56 P boot disk | `d41539f36a7fabdbcd44afec05dab754156389029e5559386ef764a3f28fd273` |
| D57 lock | `62889c56b0d36897c1501200acb1eeee3f6ae100d692327d1430a14b5ac745dd` |
| D57 predictions | `09ebcd2965cb7ba138ef85cdc877d6692256a4d7b412aaa3e8dbcc7228ae0b11` |
| D57 strict P | `e7304e71472c209d60c11f765caec48399fb80b446abc4a02c8db3facb457952` |
| D57 MAME P | `de1e4208bd50951f5e5404548b263ea3a54d8492f249a3a038c262a2253ae9a8` |
| D57 chronological Y | `b9d260f48f85f9482a472770e9efcc0812f7cfa7760495964f94a5337c86b4d3` |
| D57 chronological P | `2691b7868bdd3b325997ddbae407893a669c2bf6084afffe2da7d8f822356211` |
| D57 result | `d7828e1b4d5501b9f433770ec7a31012dd8becb492fa1f1a427dc62e28a6c91f` |
| D58 lock | `12bf7adeb70121606ba23250fa827e710dc8a9c432b722abd7e1d00ba2b66819` |
| D58 design | `3be71e8fd531e7b83cf48a1fbfb4a06196e440edc4668f6fbea8384996cae45c` |
| D58 design events | `bea552f73242a66df0d9b8fc9fdd8ddde13d04326fa776095f2ac0ac54636be5` |
| D58 scorer correction | `3b7aef43bd42e92fe51a418174a61bea20ccf9810f3c394aaec1d181393d972b` |
| D58 seal | `c8a826d9b70858a53641edc53f8169077008c76325f8a5c458b9abda16b5ae13` |
| D58 transfer | `223af50cd3ff9c89ae0bd4862a1f194ea7f069b3f9bc9ecde2e364d00e899fa9` |
| D58 transfer events | `23ce7895a1b2031e0c2195b513273689bb2de90cedd577801801461aa57af896` |
| D58 result | `28f26ce086e1dec5f21912202573eac1d0e1eac42d70fad402bcc38e221b0beb` |
| D59 lock | `501248b1beb192726635991b8854d369f53bf898b4336462417f1cfe6a600eee` |
| D59 capture | `55ee3ad35aca8843a8dd7b8a9f9d8b4353a575ca1a9d63991d4ffd5ae7a3f599` |
| D59 traces | `809cd6ef83168689730ca72f2bcadac5f91bf397f3104f56cfe1e7522accbb18` |
| D59 result | `79b9f5d4f6dad6b95eab6b1a2e41752013d41981d5c0f03aac6d65baa23ce134` |
| D60 lock | `3301a5d18c2849b2783c599ae8caa7176bea8ca1d8f856c566ac87a9e175a0aa` |
| D60 author plan | `99aa0743fd5e9684c4079165339b1629eeae4e48bfbec6cb700cd890de1c102c` |
| D60 seal | `1966f31cdde22fd66d5ba5c5aa319b91abb4c8ca86bfd2bb3acf1d5e332a96c5` |
| D60 result | `cf98b43041ff89d4d7884acc5560f6a6cf443b8fa2d6debf4ad53a9c91f6112c` |
| D61 lock | `e82b58aa858c2553065479b03301e91121b928f1e0df0c7b067a4e9249f3e174` |
| D61 capture | `3726aaf7e0b63ddaff0ac643c8d872fa3db5e1b26db063d2461645e16accbe50` |
| D61 traces | `8a5e7f5752bf6cb866c0de6c71e122c9fd5aea9491d453198b45c57d9687c03d` |
| D61 result | `1f17252a8395f499f72a46651df105c142d828ab9e3251b892e0ade202daa2da` |
| D62 lock | `72adcf8ddb478815db10f7baab463f509e564b50a8b452f2de2c9428d6a8bc5e` |
| D62 author plan | `d2958e5d503ac3f5295958a327f57d09cc6416ee0d99c7686c2613098b0fcf99` |
| D62 seal | `c3454ea9d4ebed91fb810c8bf0345bc41d6dc1e46ebdea60df794f5c9758df4b` |
| D62 entry invariant | `3a922b05c878dda58609b1908ce3e6ce20f2a139a8497441aa7516675fe4240f` |
| D62 grading | `70961b30c097acc5f69ec7132f7bf9eed37a0a5da553434874a50873d8de7b1c` |
| D62 result | `9d95907f7b52ccc43b37f8f2e228e6145dbdb3945ad0756704eba3ad08975b73` |
| D63 lock | `00f4629d1d14856c68eb2323f74c2cb32471ca2ee9e70870a142a0927d00d269` |
| D63 compiler correction | `9db65bca8d86475c62742a51ff9df221930976e766cb96a86bf32e1ece3925a9` |
| D63 D build | `26c37c7fc3535c93af4c784a0588beb759833f59636e6dd1278f4ef7c4984a30` |
| D63 D trace | `45ba8ec3f2d58c0c21438dbb20d925560dfc5bd8f5a8ea6eb61a011810ec4e4d` |
| D63 D audit | `d085163d2653ce9fb4144c5c504a3e96b99371b2dab32ac5ff86ab6d0f23289c` |
| D63 selection seal | `d8c66a32af9f5c16f741eef32bcca27943752b609ec5839def6b696cf72c4826` |
| D63 D handoff | `786a9eda2f81dafeb970565eb8b4287a57a6777d90b1836c517d571c33ab4a7f` |
| D63 D JIT | `91242e5fd4a0175abb52fa55829b198c9d6ba13fa77f490adb84934282ee1f7e` |
| D63 nomination | `86b78f55e94277dc361c22ac7a4c6acc5ac7a4d41206e6e124501442b67eb4e9` |
| D63 D interpreter | `43136e7bac43173c69cb3da2e742eed35f91def9c1bdf85ac5d6ef7611c3c38c` |
| D63 original rebuild wrapper | `2b594ad3615a0b2657525db5c000d9e50d0a2e2aa10104d368bfa74a96d563ef` |
| D63 report reconciliation | `7fb935bf80c855222b268523daf43d77bafc588f7f6aa76d46d56637fa7e24ba` |
| D63 rebuild | `7d4fe0bcc15a22508d19d57f3980cd490bba67a89697727cb2d4dab5226cfe90` |
| D63 result | `d0b522bffafc043f5c3e8586f80409049bb977058e28d38722f976bb8d879941` |
| D63 D source manifest | `fa592ea7f99e926cca09f70a888f70d391f15c8e4d1658ed3301f3b2dbe0e38b` |
| D63 D application | `6d50d004672a227286a553439be5893f3e5d2870f09871b7851913c6123e539e` |
| D63 D boot disk | `478b9f8a380c1ac2dca0061142a33161292c4b4545c7f4cbcb9c4f930fe7335a` |
| D64 lock | `d731fea4d8250124aeb22a35d065f75a201edb53519a04aed7b44b88780d245a` |

A clean-root `replicate.py --check` passed with application, linked
kernels, state, handoff and exact timing gates reproduced. That rebuild's
whole image was `838090b639b4b4ffe72d04fd3b4d0722bde797a0aebe39366347a1f913dff06c`.

### D28 · optional long measurements in the Q rebuild root

Use the `$E` from `edge_rebuild.py`. It already contains Q, its clean
and diagnostic records and the D16 and SprintAD comparison inputs.
Build the two controls, then collect all long timings. For the nominal
299 submissions, `jit` includes handoff, `interp` checks the selected
disk on the interpreter. Compare `suites`, `candidate`, `retain` and
`development`. Durations, wrapper digests and hence evidence hashes
can change.

```sh
for a in P G; do
    "$PY" "$E/$D/edge_build.py" build "$a"
    "$PY" "$E/$D/edge_check.py" "$a"
done
for a in P G Q; do
    "$PY" "$E/$D/edge_build.py" jit "$a"
done
"$PY" "$E/$D/edge_result.py" select
"$PY" "$E/$D/edge_build.py" interp Q
"$PY" "$E/$D/edge_result.py" result
```

For a separate fresh demand replay, use a disposable tree with `d03-ref`,
the D20b/D16 records and `pilot/edges.md` in place, `pilot/edges/`
absent. Run `edge_data.py run`. Compare `rows`, coverage digests, `totals`,
all 129 `choices` and `best` against the originals. The solve includes
the hash of a timed record. Re-use the archived solve and evidence when
validating the original calls; do not rerun `issue`. The manual grading
is in [cards.md](pilot/edges/cards.md).

### D21–22, only in the new root above

The fixture has its **own** dense oracle. `result` makes the selection
before `interp`. The last step builds a diagnostic disk and compares
its linked kernels to the clean nominee. It requires python-chess.

```sh
"$PY" "$R/$D/tail.py" build
"$PY" "$R/$D/tail.py" check
"$PY" "$R/$D/tail.py" result
"$PY" "$R/$D/tail.py" interp
"$PY" "$R/$D/tail_check.py" run
```

### D23–25 · numerical replay and fresh measurements

The offline scorers above run on the stored parameter arrays and compressed
panels. They recompute addresses, integer scores and decisions. D24 offline
rebuilds plans, checks transformed edges and re-prices saved per-root
traffic. Rebuilding the full event streams needs scratch inputs. The
timestamps and elapsed seconds in some **inputs** to later trials are
hashed too. For a replication of one stage keep the archived earlier
records; compare payloads, not regenerated wall times or downstream hashes.

Use disposable copies with a verified `d03-ref`, with original D20–22
records in `pilot/`. The D23 extractor needs the local `integer.QQ` files
`{base,targeted,main}_E.epd` and the architecture run's `anchors.raw`,
`sample.json`, `labels.jsonl`, `visits.npy` in `heracles/build/push/`.
Match [source digests](pilot/capacity/data.json); the multi-million-board
corpus and earlier teacher run are external. In the disposable copy,
start with `pilot/capacity/` and `build/push/d23/` absent. Run:

```sh
export OPENBLAS_NUM_THREADS=1
"$PY" "$D/capacity_data.py" prepare
"$PY" "$D/capacity.py" preflight
"$PY" "$D/capacity.py" fit
"$PY" "$D/capacity_score.py" verify
```

Check `data.json` draw, train, panels, stand counts and event hashes;
compare lane IDs, per-epoch losses, integer model and score hashes and
the full decision. The trainer uses `-march=native -ffp-contract=off`,
so even a correct new toolchain need not reproduce Adam bitwise. Retain
`d23/train.npy` and `d23/capacity.so` for the next fresh jobs, **restore
the original `pilot/capacity/`** in that copy and keep the archived D24
writer calls. With `build/push/d24/` absent, replay and compare all slots:

```sh
"$PY" "$D/islands.py" restore
PYTHONPATH="$D" "$PY" - <<'PY'
import island_score as s
info = s.load(s.DATA/'exposure.json')
proxy = s.Proxy()
for i,row in enumerate(info['single']):
    assert row['id']==i and all(row[k]==v for k,v in proxy.score([i]).items())
assert s.evaluate(info)['outcomes']==s.check()['outcomes']
PY
```

For D25, keep `pilot/recovery-fit.md`, `recovery-fit/routes.plan`,
`seal.json` and the 12 request JSONs under `recovery-fit/`. Move only
the D25 measurement outputs out of the disposable copy: `panel.json`,
`windows.*`, `fit.json`, `elapsed.json`, `result.json` and the five
slot directories. Supply the public deck inputs and TWIC 1611 below.

```sh
"$PY" "$D/recovery_route.py"
"$PY" "$D/recovery_data.py" heracles/build/discovery/twic1611g.zip
"$PY" "$D/recovery_fit.py" fit
"$PY" "$D/recovery_score.py" verify
```

Compare `panel.json`, both traces, event and retained-window digests, all
ten model arrays and `decision`. To repeat just the fits, leave the
original panel and windows in place and omit the TWIC step. The training
directories use the D23 name `J1`/`J2` **within** each new slot. Do not
run either author or route script with `issue` for a replication.

## Component and historical replays

Use a separate copy of the repaired tree without `heracles/build/` for
the following fresh build names. Keep the archived `pilot/` as inputs,
including the pre-measurement locks and controls. Write scratch results
elsewhere. Historical cases require `git show` on `c234994` (A), `2728e7b`
(B), `c990605` (E), `5c2ae93` (F), `4744689` (BH) and `b2c2295` (I).
The full identities and paths are in `pilot/controls/` and the port scripts.
For A/B export and fidelity, the local FE checkpoint below must hash to
`bf014a5b31897b0f6a197c1f699c9d4763840d5cd7d11f87df0d8bb9292e2fdd`.

```sh
W=$(mktemp -d /tmp/opencode/heracles-replay.XXXXXXXX)
FE=$HOME/heracles_review_work/qq/net_FE_5.57M_matskip.bin
"$PY" "$D/history.py" A "$W/A" --mac --checkpoint "$FE"
"$PY" "$D/history.py" B "$W/B" --mac --checkpoint "$FE"
"$PY" "$D/visibility.py" E "$W/E"
"$PY" "$D/visibility.py" F "$W/F"
"$PY" "$D/fidelity.py" "$W/fidelity.json" "$FE"
for k in P I G R T U X Y; do
    "$PY" "$D/layouts.py" "$k" "$W/layout-$k" "$W/$k.json" --checkpoint "$FE"
done
for k in G R T U X Y; do
    "$PY" "$D/layout_replay.py" "$k" "$W" --checkpoint "$FE"
done
for k in A9 B BH BP; do
    "$PY" "$D/ports.py" "$k" "$W/port-$k" "$W/port-$k.json" --checkpoint "$FE"
done
```

`checklayouts.py` binds the disk to `pilot/K.json` relative to its own
`HERE`. `layout_replay.py` supplies the fresh matching records in a
temporary tree after checking the old resource fork, sources, space,
configuration and host traces. It rechecks the full disk digest against
the **new** record and compares the proof and transitions with the
archive. Tested end to end for G: all 268,402,689 pairs passed.

For the exact controls and host-only opportunity screens:

```sh
for k in ref rotate pad; do
    "$PY" "$D/timing.py" build "d03-$k" "$k"
done
"$PY" "$D/timing.py" validate d03-ref d03-rotate d03-pad
for k in ref rotate pad; do
    "$PY" "$D/timing.py" measure "d03-$k" "$W/$k-jit.json"
done
"$PY" "$D/timing.py" measure d03-rotate "$W/rotate-interp.json" --interp
"$PY" "$D/census.py" d03-ref "$W/census" "$W/census.json"
"$PY" "$D/refusals.py" d03-ref "$W/refusals" "$W/refusals.json"
"$PY" "$D/recheck.py" d03-ref "$W/evidence" "$W/evidence.json"
"$PY" "$D/owner.py" "$W/owner.json"
"$PY" "$D/picker.py" count "$W/scans.json"
for k in stock scalar dblt; do
    "$PY" "$D/picker.py" "$k" "$W/scan-$k" "$W/scan-$k.json"
done
"$PY" "$D/hotpick.py" d09-pick "$W/pick.json"
"$PY" "$D/hotpick.py" d09-both "$W/both.json" --combined
"$PY" "$D/field.py" solve "$W/equations.json"
for k in G0 G1 G2 G3 S0 L0 S1 L1; do
    "$PY" "$D/field.py" "$k" "$W/bench-$k.json"
done
"$PY" "$D/transitions.py" "$W/states.json"
"$PY" "$D/package.py" build "$W/package.json"
"$PY" "$D/package.py" check "$W/package-jit.json" --build-record "$W/package.json"
"$PY" "$D/package.py" transfer "$W/package-transfer.json"
```

To collect new long timings for a rebuilt D10 slot, pass the *new* bench
record to `longrun.grade(slot, path, destination, None)`. The original
nomination seal includes the precise old disk and build-time metadata;
it does not authenticate a rebuild. Use `timing.py measure NAME FILE
--interp` for interpreter comparison of any exact variant.

D15 and D19 use fixed output paths. In a disposable copy, move the
corresponding `d15-*.json` and `attacks/` results aside first. Use
`partition.py build C`, then `partition.py check C`, and `domain.py build W`
followed by `domain.py check W` (also J and H). Use `partition_check.py
OUTPUT d03-ref d15-C d15-W2 d15-J2 d15-H2 --end-ranks`. W/H/J **without**
the repair are failed controls. For D19 use `attacks.py build` and
`attack_check.py`; remeasure via `longrun.grade` as above. Do not run
`nominate` to reproduce a recorded score.

## Histories, labels and games

Archive sources: TWIC [1610](https://theweekinchess.com/zips/twic1610g.zip)
(`b7c783988f6158fbe398d21b60b4a9e662c8f3366d513b5d5011c650a1d754b8`),
[1611](https://theweekinchess.com/zips/twic1611g.zip)
(`d2d3a36f10801fd5615a30a3a20c71fd3f67966527ccf88484aefa14e66f27c9`),
[1612](https://theweekinchess.com/zips/twic1612g.zip)
(`22e36f92673bdabdf56605aadb6e9dfcca4bcb6b2692771a5e361df67fdd7303`),
[1613](https://theweekinchess.com/zips/twic1613g.zip)
(`15b2991a745976a6a01f474058001fc1a7c10ec43faf5b8cbb5bb88a213f9d50`),
[1614](https://theweekinchess.com/zips/twic1614g.zip)
(`32a88f4a4157640917e86a48e02cfd876d678ba04807e33d560d052c3d035384`),
[1615](https://theweekinchess.com/zips/twic1615g.zip)
(`5e66c775967bea9512936a554ca97eaff7da6e4c03cc461b788ef39c6840f83b`),
[1616](https://theweekinchess.com/zips/twic1616g.zip)
(`c4a69317f9ef56541c428d5bc8259062d5e9d58657e8e715dc643d48812e97d5`)
and [1617](https://theweekinchess.com/zips/twic1617g.zip)
(`afe944c0c31e728ce2dc79ff90717f46b9ec3bdf15c7fb1dd017e99c47eb954f`).
Only re-sampling needs the earlier public deck files under
`heracles/build/push/decks/`; compare their hashes to `clock-panel.json`.
`mining.py ZIP OUTPUT` reconstructs `cohort.json` and `timed.py sample ZIP
OUTPUT` reconstructs `clock-panel.json`. The latter panel's six-ply keys
are distinct internally. Exclusions at eight and ten plies and sampled
positions do not prove independence from all past games. Keep sealed
panels and their membership out of development.

* `tickets.py d03-ref SCRATCH_DIR OUTPUT` replays the 400 retained histories,
  including the independent baseline. Compare `work`, nominations, fires,
  event-file digests and actual submissions; durations vary.
* Only to buy labels again: `price.py NEW_DIR 6` uses the archived D13
  submissions. `calibrate.py TWIC1611_ZIP NEW_DIR` also re-samples and
  re-searches D18; it needs an exact `Bsafe` build. Both require the
  binaries in `trials/judge.py`. Check `.plan` executable digests before
  interpreting differences. `.jsonl` contains keyed scores, utility,
  reached depth, counts and score type, not full UCI transcripts. Process
  completion order can change. Compare by the first four fields.
* For a full game replication, use a fresh root with `d03-ref` and
  `d16-all`, **current** `ref-jit.json` (from `timing.py measure`),
  `combined.json` and `combined-result.json`, the original `clock.md` and
  `clock-panel.json` only for D17. Run `timed.py control` then
  `clock_score.py control`. Require exact symmetry before `timed.py match`
  then `clock_score.py match`. `timed.py` checks every host replay at its
  actual stop, recording all pairs under `build/push/pairs/d17-*`. This
  is an engineering replication of the same histories; do not count it
  as another sample or extend D17.

### D26 · synthetic-clock stop

`cash.py` with no arguments reconstructs the legal histories, observed
bits, interrupted submissions, prompts, author rankings and seal, then
requires the archived prices and decision. To repeat the searches use a
disposable tree with a verified `d03-ref`. Keep the recorded `writers/`,
`panel.json`, `design.json` and `seal.json` as inputs to the transfer.
`cash_data.py transfer` checks the **original** design hash including
elapsed time. Move `transfer.json` and `result.json` aside in that copy.

```sh
"$PY" "$D/cash_data.py" transfer
"$PY" "$D/cash.py" result
```

For an independent sample and first half use a second copy with `cash/`
absent, public deck files plus D13/17/18/25 panels in place:

```sh
"$PY" "$D/cash_data.py" sample heracles/build/discovery/twic1612g.zip
"$PY" "$D/cash_data.py" design
```

Compare `panel.json`, `rows` on each block including warm-ups, iterations,
snapshots, both submissions, and `scores` in the new result. Skip `issue`.

### D27 · sibling replies

The no-argument scorer above verifies the lock, D26 inputs, both event
archives, per-root accounting and stock submissions, reconstructs the
boards and moves with python-chess and recomputes the nominations and
transfer result. `""` in the JSON is pass. The suffix histories, SEE and
search directions are recorded observations. Re-execute the forks to
check these. Use a disposable copy with a verified `d03-ref`, all of
`pilot/cash/` and the original D27 design and sealed request files.
Move `transfer.gz`, `transfer.json` and `result.json` out of `replies/`
there first:

```sh
"$PY" "$D/reply_data.py" transfer
"$PY" "$D/reply_score.py" result
```

For a separate design rebuild use another copy with `replies/` absent
and run `reply_data.py design`. Compare decompressed events, `sources`,
`lines`, `inventory` and scores. The executable can include temporary
paths; times and their containing file hashes may change. Do not reissue
the requests or attach a new design record to the original seal.

### D29 · common opponent

`benchmark_score.py` with no arguments re-referees the two stored game
ledgers, checks manifests and clocks, and recomputes all paired statistics
and decisions. Host searching was a separate step inside `benchmark.py`.
To regenerate the starts, supply the earlier **public** decks, retained
panels through D26 and TWIC 1613. With `panel.json` present, `sample`
requires exact equality.

```sh
"$PY" "$D/benchmark.py" sample heracles/build/discovery/twic1613g.zip
```

For a full replication in a disposable copy use the original R, Q and
S images and manifests (including their isolated sources and executables),
the original D17 control, all D28 evidence, pinned driver, ROM, Max Plus
and `chess` 1.11.2. The checks intentionally bind the *whole* tested disks,
not merely rebuilds with the same applications. Keep `benchmark.md` and
`benchmark/panel.json`; use absent output paths for both arms in
`build/push/pairs/d29-*` and `pilot/benchmark/`. These are closed games;
replications don't add observations.

```sh
"$PY" "$D/benchmark.py" Q
"$PY" "$D/benchmark.py" R
"$PY" "$D/benchmark_score.py" result
```

Compare game records and decisions. Raw game order is restored before
compression. Bill and result evidence hashes include paths and wall time.

### D30 · same disks in strict Max Plus and MAME

Offline `cross.py` checks the five stored logs, model fit and decisions.
For new timings in a disposable copy supply the same R and Q disks,
Q ELF, ROM and Max Plus as above, and `/usr/bin/mame` 0.277 matching the
[lock](pilot/cross.md). Start without `pilot/cross/`. Each external job
splits the local ROM into two temporary chips and copies the raw disk.
It uses no keyboard, dummy SDL video and audio, and a private home under
`/tmp/opencode`. The driver writes only the application's published input
fields. It waits for TT publication, checks the Q bank and a knight edge
and its inverse, and sends 299 mailbox commands including 13 searches.

```sh
for run in R-strict Q-strict R Q R37; do
    "$PY" "$D/cross.py" "$run"
done
"$PY" "$D/cross.py" result
```

Compare `measurements`, `frames` and held-out prediction errors. Host
throughput is included in MAME stdout but never used as a guest metric.

### D31–32 · matching, export and linked checks

Offline `lane_solve.py` reruns matching, validates the stored nomination
before reading check histograms, then recomputes every predicted control
and decision. `joint_result.py` checks the stored builds, proofs, timings,
paired differences, interaction and cross-emulator decisions. `proof`
executes the C whitelist over the ten stored linked byte sequences.
`joint_rebuild.py` independently extracts the selected programs from
a fresh link. The code uses `/tmp/opencode` for the verifier.

For fresh D31 observations use a disposable copy with verified `d03-ref`,
the earlier records through D30, `lanes.md` present and `pilot/lanes/`
absent. Use an x86-64 CPU with POPCNT. Compare histograms, rows, programs,
plans, prices and validation scores. Times enter the record hashes.

```sh
"$PY" "$D/lane_data.py" design
"$PY" "$D/lane_solve.py" select
"$PY" "$D/lane_data.py" checks
"$PY" "$D/lane_solve.py" result
```

For full D32 timing use a **separate disposable copy** with D28-Q
and its matching build record, original records through D31 (including
the D30 comparison), `joint.md`, no `pilot/joint/` and no `d32-*` builds.
Use the D30 tools above. Compare application, header and body hashes,
boot data, all per-suite ticks and decisions. As before, the HFS wrapper,
ELF, timings of the host jobs and dependent evidence digests can differ.

```sh
for a in P B J G; do "$PY" "$D/joint_build.py" "$a"; done
for a in P B J G; do "$PY" "$D/joint_check.py" "$a"; done
for a in P B J G interp strict mame; do "$PY" "$D/joint_time.py" "$a"; done
"$PY" "$D/joint_result.py" result
```

### D33–34 · reduced scouts and intermediate-depth forks

Offline `scout_score.py` reconstructs the design solve, conditional
request decision (no requests), seal, transfer solve and gates.
`rung_score.py` checks the D34 trace hashes against decompressed D33,
every eligible retry, periodic controls, bills, prices and both solves.
The D33 selector groups observations by feature masks and ancestor paths;
the detailed reports use a separate chronological interval sweep.

For fresh observations use a disposable tree with `d03-ref`, D26,
D32 and both locks present, `pilot/scouts/` and `pilot/rungs/` absent.
Check the conditional call gate before issuing the D33 seal. The original
design has zero jobs. Run these in order; later stages pin earlier records.

```sh
"$PY" "$D/scout_data.py" design
PYTHONPATH="$D" "$PY" -c 'import scout_score as s; assert not s.jobs(s.study("design"))'
"$PY" "$D/scout_score.py" issue
"$PY" "$D/scout_data.py" transfer
"$PY" "$D/scout_score.py" result
"$PY" "$D/rung_data.py" design
"$PY" "$D/rung_score.py" select
"$PY" "$D/rung_data.py" transfer
"$PY" "$D/rung_score.py" result
```

Compare decompressed events, `sources`, stdout `lines`, bills, choices,
per-rule scores and gates. Temporary source paths in assertions can affect
executable hashes, and durations affect the dependent digests.

### D35/b · direct TT refusals

`bridge.py` without arguments checks the archived source hashes (using
`pre-footer.diff` in a temporary directory), all eight audit footer
lines, D12 digests after removing the new V and Q lines, every root,
interval union, classification, seal and decision. `resume` was used
only to recover the two original measurements after the reader stopped.
For a fresh run in a disposable tree, retain `d03-ref`, D11/12/32,
`bridge.md`, `bridge-footer.md` and the diff, omit `pilot/bridge/`.

```sh
"$PY" "$D/bridge.py" design
"$PY" "$D/bridge.py" transfer
"$PY" "$D/bridge.py"
```

Compare decompressed event streams, iterations, source files, accounting
and choices. A fresh design uses the corrected reader from the start.

### D36 · executable row orders

`loom_result.py` reconstructs the prompts and all four serialized
requests, parses the replies, checks the three-swap probe and seal,
recomputes all 96 prices including duplicates, verifies first fit by
a separate occupancy algorithm, and checks D28 traffic and decoded J
differences. It needs the D32 records, not a working Mac image. For the
intermediate choices use `loom.py` and `loom_route.py` without arguments.
The original order was `loom.py issue`, `loom_route.py issue`, then
`loom_result.py result` in a clean `pilot/loom/` namespace. The two
`issue` commands are live experiments; the second buys calls only on
selector disagreement with at least two distinct valid author programs.

### D37 · packed directory and live memory

`spool_time.py` without arguments reconstructs address coverage, checks
source and record hashes, compares the two cores with J, and repeats
the resource and timing decision. Reconstruct the failed reader with
`git apply -p0 --unidiff-zero` on `pre-spool-reader.diff` in a temporary
copy of `spool_check.py`; see [incident](pilot/spool-reader.md).

For new timings use the fresh `$SP` root above. From there run
`spool_time.py jit` then `spool_time.py interp` under `heracles/discovery/`.
Compare `ticks`, `checks` and `resources` against the original `pilot/spool/`
records. The `result` writer requires the original J measurement identities;
the rebuilt parent and its derived records have new digests.

### D38/b · tagged auxiliary masks

`weft_score.py` verifies the three complete D35 stream identities, uses
`pre-forced.diff` in a temporary copy for the two design observations,
checks forced exits and slot ownership, reconstructs the scans, prices,
design choices and decision. `X` records have the fixed `fields` followed
by `:` and `known` predecessor bins nearest first. `Y` closes a root with
the 20 counters. For a fresh replay use a disposable tree with a verified
`d03-ref`, original D35 and D37 records, locks and diffs, `pilot/weft/`
absent:

```sh
"$PY" "$D/short_roots.py"
"$PY" "$D/weft_data.py" design
"$PY" "$D/weft_score.py" select
"$PY" "$D/weft_data.py" transfer
"$PY" "$D/weft_score.py" result
```

Compare decompressed streams, `sources`, `lines`, `prior`, `bill`,
`table`, `picks`, `tests` and `gates`. D38b uses the corrected reader
throughout when reproducing. No assistance from a model or the guest.

### D39 · proof return convention

`parcel_result.py` checks the pinned records including D37, recomputes
the linked arithmetic comparison, trace totals, footer checks, routing
requests and JIT gates. Long streams were hashed in temporary storage.
To regenerate from scratch in a disposable tree, keep all older records,
verified D37 build and `pilot/parcel.md`, omit `pilot/parcel/` and all
`d39-*` builds. Use the little-endian host above:

```sh
"$PY" "$D/parcel_build.py" all
"$PY" "$D/parcel_trace.py" all
for arm in B M L P H; do
    "$PY" "$D/parcel_check.py" "$arm"
done
```

Compare `application`, `uci`, `changes`, `suites` (including `stream`),
`physical` and `link`. Each event is eight little-endian 16-bit fields,
see [parcel_trace.h](parcel_trace.h). To repeat timings without new
requests, use a separate copy of the original builds and evidence through
`seal.json`, excluding the D39 `*-handoff.json`, `*-jit.json`, nomination
and result. Use `parcel_time.py ARM jit` for M L P H, then
`parcel_result.py select` and `parcel_result.py result`. Compare ticks
and gates; elapsed times and dependent digests will vary. The short
nominee missed the JIT gate. Do not run `issue` to replay the seal.

### D40 · unchecked horizon gateway

`threshold_result.py` reconstructs the layout checks, linked entry loads,
call and jump verification, selections, JIT and interpreter gates and
fresh-root record checks. `threshold_write.py` and `threshold_wire.py`
without arguments check only the archived requests and proposed formats.
`issue` starts a live experiment. For a new comparison use a disposable
copy of the original tree with all earlier evidence and verified D37
build. Omit `d40-*` builds; keep only `writers/` and `calls.json` in
`pilot/threshold/` at the start. Use a little-endian host:

```sh
"$PY" "$D/short_roots.py"
"$PY" "$D/threshold_wire.py" select
for arm in C W G SF; do
    "$PY" "$D/threshold_build.py" "$arm"
    "$PY" "$D/threshold_trace.py" "$arm"
    "$PY" "$D/threshold_check.py" "$arm"
done
"$PY" "$D/threshold_time.py" seal
for arm in C W G SF; do
    "$PY" "$D/threshold_time.py" "$arm" jit
done
"$PY" "$D/threshold_result.py" select
```

Check that `nomination.json` names G. Only then run `threshold_time.py G
interp` and `threshold_rebuild.py NEW_ROOT --record` in the disposable
copy, followed by `threshold_result.py result`. Compare `application`,
`suites`, `cases`, `physical`, `link`, `ticks`, `resources` and decisions;
elapsed times, timestamps and dependent digests may change.

### D41 · reversible paths

`orbit_keys.py` recomputes ordered transitions, 48-bit cross-color XORs
and packed tables. `orbit_score.py` also joins all three observation
generations (D35, D38 and D41), decodes predecessor keys and preorder
paths (distance in the bits above bit 47), checks edge membership and
actual conflicts, and reconstructs both nominations, prices and decisions.
To regenerate use a disposable copy with a verified `d03-ref`, original
D35, D38 and D40 evidence and no `pilot/orbit/`:

```sh
"$PY" "$D/short_roots.py"
"$PY" "$D/orbit_keys.py" build
"$PY" "$D/orbit_data.py" design
"$PY" "$D/orbit_score.py" select
"$PY" "$D/orbit_data.py" transfer
"$PY" "$D/orbit_score.py" result
```

Compare `checked`, decompressed streams, `sources`, `D35`, `D38`,
`lines`, `tally`, `examples`, `table`, `picks` and `gates`. D41 is an
observer on the original tree. It uses G prices but the SprintAD replay.

### D42 · repeated use of KD2:1

`wake_score.py` checks the seal against the baseline returns, D41
offered windows, writer IDs, covered intervals and prices. It verifies
the active event hashes, compares compact and audited output, walks the
retained paths, rechecks legal moves and scores both common-depth
milestones. The full live ownership and dual-predicate assertions ran
during collection. In a disposable copy with the verified `d40-G` tree,
D35–41 evidence, [launcher note](pilot/wake-launch.md) and no `pilot/wake/`:

```sh
"$PY" "$D/short_roots.py"
"$PY" "$D/wake_data.py" baseline
"$PY" "$D/wake_score.py" select
"$PY" "$D/wake_data.py" active
"$PY" "$D/wake_score.py" result
```

Compare `builds` by source, lines and work, the six decompressed event
streams and the `blocks` of both seal and result. The collection records
include wall time. `B` rows arrive at return, not entry. `A` rows include
the predecessor sequence before `:` and the future preorder after it.
`I` records are cumulative at completed depths, `R` at submission.

### D43 · matched cyclic-clock games

Offline `tempo_score.py` checks the D43 sources, D29 pins, two manifests,
compressed turn logs, rule outcomes, wallets, paired comparison and
precision replication. Host replay used the actual stops in `tempo.py`.
With D29's public inputs, D29 panel and TWIC 1614, check the starts:

```sh
"$PY" "$D/tempo.py" sample heracles/build/discovery/twic1614g.zip
```

For a separate engineering replication, use D29's toolchain and original
R, Q and archived S trees, the D40 tested G tree, and evidence through
D42. In that disposable copy start with `tempo/panel.json` alone in
`pilot/tempo/`, no `build/push/pairs/d43-*`. Run both arms before scoring:

```sh
"$PY" "$D/tempo.py" G
"$PY" "$D/tempo.py" R
"$PY" "$D/tempo_score.py" result
```

Compare the turns, per-opening contrasts, clock and method decisions.
Bill paths and wall time can vary. D43 is closed.

### D44 · gateway timings and mailbox diagnosis

The three offline checks above reconstruct the passive scan, verify the
corrected W observation and score all shared indices with the original
D30 fit. [Charge correction](pilot/echo-counts.md): count submitted work
from the SprintAD oracle. In a disposable tree for new measurements,
use D30's tools and ROM, the two original D40 G/W trees and all D30,
D32 and D40 inputs. Keep the original `echo/W-mame.json` **failure**
and `echo/passive.json` as pinned evidence. Start without the other
four captures and result in that copy.

```sh
"$PY" "$D/echo.py" G-strict
"$PY" "$D/echo.py" W-strict
"$PY" "$D/echo.py" G-mame
"$PY" "$D/echo_resume.py" run
"$PY" "$D/echo_score.py" result
```

Compare internal ticks, `comparisons`, `calibration` and `frames`.
`echo_resume.py` writes `W-live.json`. To investigate only the boot
problem, separately run `echo_boot.py capture` without `passive.json`
in a different copy retaining the failure. Compare the `COPY` lines
and `audit()` output. The original passive hash includes wall time.
Do not attach a new capture to the old authorization.

### D45 · paired depth attribution

`split_score.py` resamples D43's stored G ledger, checks S against
`be3baf421f195e95f06735389a8c5ca48971d24e`, verifies legal moves and
endpoint controls, regenerates the seal and reconstructs attributions
both by permutations and by interaction coefficients. To repeat in
a disposable copy with the original D43 evidence and D40 G and S
trees, start without `pilot/split/`:

```sh
"$PY" "$D/split_data.py" sample
"$PY" "$D/split_data.py" design
"$PY" "$D/split_score.py" select
"$PY" "$D/split_data.py" transfer
"$PY" "$D/split_score.py" result
```

Records are panel row then `arms` order, warm-up before target, with
one process per row and arm. Compare `answers`, `stats`, `effects` and
decisions. `changes` counts unequal submitted moves, scores, depths, in
that order. The ablations deliberately reuse refused scores on the host.

### D46 · projected predecessor histories

`footprint_resume.py` runs the locked `footprint_result.py` scorer with
the [D46b transfer reader](pilot/footprint-build.md). This rechecks
the stored comparison with the independent full writer and counterfactual
baseline, every legal iteration and submission, active vs compact builds,
recorded permission witnesses, prices, menus and errors, then transfer
and the locked decisions. No model service is needed. To regenerate the
panel with the public exclusions above:

```sh
"$PY" "$D/footprint_panel.py" heracles/build/discovery/twic1615g.zip heracles/build/discovery/twic1616g.zip
```

For new searches supply D40 G and the original evidence through D45. In
one disposable copy with just the D46 panel in `pilot/footprint/`, run
`footprint_data.py design`. In another with the **original** design,
inputs, `routes.plan`, 12 replies and `seal.json` but absent `transfer*`,
`normalized-*` and result:

```sh
"$PY" "$D/footprint_resume.py" transfer
"$PY" "$D/footprint_resume.py" result
```

The original transfer launcher stops before searching because assertion
strings contain temporary paths. The new launcher checks raw identity
with design for all non-audit binaries. For each audit build the reader
reconstitutes both transfer binaries from `normalized-*.gz`, six paths
and a GNU build ID, then checks the raw and canonical hashes. The design
audit binaries have no archived canonical hash. Compare `lines`, `work`,
decompressed events and the decisions. `A` is an available
grant, followed by source and target suffixes then `:` and the inspected
descendants for unequal histories. `E` closes a counterfactual on G.
`I` and `R` are cumulative operation counts at iteration and submission.
Builds include a 30-case preflight per active policy. The seal binds
the design record including time. Do not reissue the calls.

### D47 · replication on the timing workloads

Offline `stride.py` checks the D46b executable identities and all three
sets of grants and prices, including two-turn imports and the forced
shortcut. To repeat on D40 G in a private copy with evidence through
D46b and no `pilot/stride/` directory:

```sh
"$PY" "$D/stride.py" baseline
"$PY" "$D/stride.py" select
"$PY" "$D/stride.py" active
"$PY" "$D/stride.py" result
```

Compare `blocks`, `counts` and decisions; the raw audit binaries and
digests of records containing time or paths can vary. G's observer
still measures all four possibilities but only P is priced and exercised.

### D48 · exchange traffic

`bargain_write.py` verifies the two prompt variants, four archived calls
and seal. `issue` spends requests; omit it for replication. `bargain.py`
reconstructs the arithmetic, traffic balances and funding decisions.
The [operator marks](pilot/bargain/marks.md) are a separate input.
For a new traffic pass on little-endian Linux, in a disposable copy
with original D40 G and D48 evidence through the marks but without
`bargain/observed.json` or `bargain/result.json`:

```sh
"$PY" "$D/bargain.py" collect
"$PY" "$D/bargain.py" result
```

Compare the complete `suites` including three 12-byte-per-call stream
hashes, `theorem`, `blocks` and both decisions. Paths in assertions and
elapsed time may change the observer and dependent digests.

### D49 · fused exchange and threshold

`balance_result.py` regenerates the eight diagnostic packets, checks
stored linked, register/board and physical results and redoes the
selection, factorial effects, full timing gates and rebuild checks.
The fresh-root procedure above exercises Y. For a new four-way run use
a disposable copy with the original D40 builds and evidence through D48,
`pilot/balance.md` but no `pilot/balance/` or `d49-*` builds:

```sh
for arm in F X D Y; do
    "$PY" "$D/balance_build.py" "$arm"
    "$PY" "$D/balance_check.py" "$arm"
done
"$PY" "$D/balance_time.py" seal
for arm in F X D Y; do
    "$PY" "$D/balance_time.py" "$arm" jit
done
"$PY" "$D/balance_result.py" select
```

Require `candidate` Y. Run `balance_time.py Y interp`, then
`balance_rebuild.py NEW_ROOT --record` and `balance_result.py result`
in that copy. Compare application, panel, normalized code, checks,
resource minima, ticks and decisions. Evidence recording elapsed times
or timestamped images will have different digests.

### D50 · iteration completion curves

`stairs.py` needs D46/b and D47 records, including their P event files.
It rechecks every shared milestone against the earlier decisions, prices
all available finishes, integrates the curves two ways, then reranks
truncated prefixes and checks the stored full-cap outcomes. No search,
models or emulator. `stairs.py result` writes a missing `pilot/stairs.json`.

### D51 · last paired speed screen

Use `pace_score.py` for offline re-refereeing, paired statistics and
the first-stop review. It reads both archived rows. `pace.py sample
heracles/build/discovery/twic1617g.zip` rechecks sampling with the
public development inputs through D46. To replicate the runner in an
isolated copy with the original D43 prerequisites, D49 Y and all
evidence through D50, retain only `panel.json` in `pilot/pace/` and
start without `build/push/pairs/d51-*`:

```sh
"$PY" "$D/pace.py" Y
"$PY" "$D/pace.py" R
"$PY" "$D/pace_score.py" result
```

The runners perform the host replays. Compare turns, outcomes, paired
increments and gates. Wall time and paths in the bills may differ.
Replication on the same openings supplies no new game evidence.

### D52 · event prices and timing transfer

`tariff_score.py` re-fits the rational predictions, verifies the D44
controls and timing manifests and reconstructs all errors. For a new
measurement, use D44 tools and evidence plus the original D49 Y tree
and D48–49 records. Start without `pilot/tariff/` in a disposable copy:

```sh
"$PY" "$D/tariff.py" seal
"$PY" "$D/tariff.py" strict
"$PY" "$D/tariff.py" mame
"$PY" "$D/tariff_score.py" result
```

Compare predictions, live checks, submissions, ticks and errors. The
MAME capture includes host speed; judge the guest observations.

### D53 · inherited search state

`inherit_score.py` reconstructs the 64 first different turns from D51,
validates the host lines, rechecks endpoints against both ledgers and
recomputes switch effects and warm-up costs. To repeat the searches,
use a disposable copy with the tested D49 Y tree (including the exact
manifest), earlier builds and evidence through D52, `pilot/inherit.md`
and no `pilot/inherit/`:

```sh
"$PY" "$D/inherit.py" collect
"$PY" "$D/inherit_score.py" result
```

Compare the decompressed `lines.gz`, all effects and counts. The
capture includes the host executable digest and elapsed time.

### D54 · reader split and sparse regression

`relay_score.py` reconstructs the cases, reads the binary pack, checks
the three records against D53 and one another, and redoes attribution
and resampling. To repeat just the searches from the pack, copy the
original D53 records, D49 build and D54 collection and pack to a
disposable tree. Start without `replay.json`, `plain.json` or
`result.json`. To include collection, start without `pilot/relay/`
and run the first line too:

```sh
"$PY" "$D/relay.py" collect
"$PY" "$D/relay.py" replay
"$PY" "$D/relay.py" plain
"$PY" "$D/relay_score.py" result
```

Use the original D53 capture because its digest is pinned. Compare
decompressed pack bytes, per-leg trace digests, iteration lines,
hints, work and decisions. Elapsed seconds change downstream identities.
The raw chronological streams are hashed and discarded during each
run. This little-endian fixture covers exactly the recorded searches.

### D55 · writer equivalence and snapshot limits

`stamp_write.py` verifies the four stored replies and request hashes.
`stamp_resume.py` checks the [first batch](pilot/stamp/failure.json),
the [operator marks](pilot/stamp/marks.md), the finite proof, the
corrected records and the funding decisions. It reconstructs commands
including the split first leg. The original `stamp.py collect` stops
on the documented stale snapshot; its failed record supplies all three
successful timing workloads and the first R comparison.

For a live repeat use little-endian Linux, a disposable copy with the
original D49 Y build, all evidence through the D55b restart lock
**including the first batch**, and no `pilot/stamp/observed.json` or
`pilot/stamp/result.json`:

```sh
"$PY" "$D/stamp_resume.py" collect
"$PY" "$D/stamp_resume.py" result
```

Compare all `observations`, case digests, `suites`, `pooled` and
`halves`. The build and elapsed seconds can change the capture hash.
The 24-byte event streams are checked before disposal. Use dense
chronological controls for physical write frequencies.

### D56 · stack-packed table writer

`imprint_result.py` regenerates the arithmetic tests and independent
packets, checks the recorded links, calls and tables, then redoes short
selection, JIT and interpreter gates, method contrasts and fresh-root
identity checks. Use the rebuild above to exercise P. To repeat all
arms use a disposable copy with the original Y build and records through
D55b, `pilot/imprint.md`, `pilot/imprint-reader.md` and the reverse diff
`pilot/pre-imprint-reader.diff`, without `pilot/imprint/` or `d56-*` builds:

```sh
for arm in C V P A; do
    "$PY" "$D/imprint_build.py" "$arm"
    "$PY" "$D/imprint_check.py" "$arm"
done
"$PY" "$D/imprint_time.py" seal
for arm in C V P A; do
    "$PY" "$D/imprint_time.py" "$arm" jit
done
"$PY" "$D/imprint_result.py" select
```

Require `candidate` P. Run `imprint_time.py P interp`, then
`imprint_rebuild.py NEW_ROOT --record` and `imprint_result.py result`
in that copy. Compare the applications, normalized writer and call
sites, table hashes, resource minima, submissions, ticks and gates.
For the failed reader source apply the reverse diff in a temporary
copy only, following the [incident report](pilot/imprint-reader.md).

### D57 · writer timing on played histories

`postage_score.py` reconstructs all four fits and predictions, checks
D52's controls, both ledgers' stops and every submission, then redoes
the external and chronological comparisons. To repeat in a disposable
copy, use D52's tools, original Y and D56 P builds, earlier evidence
including both D55 batches and `pilot/postage.md` but no `pilot/postage/`:

```sh
"$PY" "$D/postage.py" seal
"$PY" "$D/postage.py" strict
"$PY" "$D/postage.py" mame
"$PY" "$D/postage.py" Y
"$PY" "$D/postage.py" P
"$PY" "$D/postage_score.py" result
```

The last two guest runs use six workers each, fresh boot per history.
Compare `jobs`, rational models, submissions, internal ticks and gates.
R and Y in `jobs` denote sources of stops, Y and P in the captures are
the disks executing those stops. The protocol uses no wall-clock stops.

### D58 · displaced table entries

`spill_score.py` checks played prefixes, stops, D55 overlaps, interval
records and the direct cutoff arithmetic. It recomputes unions, costs,
selection and transfer from the stored blocks. For a fresh collection
use a little-endian host, verified `d56-P`, all earlier evidence through
D57 and `pilot/spill.md`, starting without `pilot/spill/` in a disposable
tree. Use the [corrected scorer](pilot/spill-pass.md).

```sh
"$PY" "$D/spill.py" design
"$PY" "$D/spill_score.py" seal
"$PY" "$D/spill.py" transfer
"$PY" "$D/spill_score.py" result
```

Each `.gz` concatenates the 40-byte little-endian events in leg order,
then search and return order. `records` includes the byte boundaries,
iteration lines and counts. Compare the decompressed streams, `records`,
`openings`, both sections and decisions. The live dependency and physical
cache checks run during collection. Paths and times can change identities.

### D59 · interrupted iteration and following search

`dividend_score.py` reconstructs all commands, checks the records and
legal iterations against D58, resolves the probes independently from
complete buckets and recomputes the poll areas, switch effects, review
orders and opening bootstrap. For new measurement, use D58's host and
P build with all previous evidence, `pilot/dividend.md` and no
`pilot/dividend/` in a disposable copy:

```sh
"$PY" "$D/dividend.py" collect
"$PY" "$D/dividend_score.py" result
```

In the decompressed lines `C` is chronological and `E` the matched
early finish. `#` compares their stored states. `P` contains a root or
child probe with both raw little-endian buckets. Search lines `0123+`
use EE, FE, EF, FF and extended EE respectively, T before H. The C
driver carries a 4,096-bin shadow per slot through every restore.
Compare raw lines, work, `audits`, `blocks`, `pooled` and `intervals`.

### D60 · predict interruptions from completed levels

`forecast_score.py` starts by reconstructing D60's two prompts, four
requests, parsed expressions and all design choices. It derives the
features from D51 and D58, repeats the calculation on truncated prefixes,
then replays each frozen rule in order. `rows` in each result holds the
opening, color, absolute ply, alarm depth, credit, lost counts and
move-change bit. Only credited rows use D59's successor outcomes.
`forecast_write.py` with no argument checks the seal alone.

For a new **stochastic** rehearsal, start a disposable copy with
everything through D59 and `pilot/forecast.md`, without `pilot/forecast/`.
`forecast_write.py issue` issues four OpenAI calls and freezes before
transfer. `forecast_score.py result` writes that run's scores. Replaying
the archived trial needs neither the service nor a new engine search.

### D61 · history with an independently fixed count budget

`residue_score.py` checks the control lines and overlapping successor
prefixes against D59, reconstructs ten depth curves per case, and
repeats both attribution calculations, the budget comparison and the
opening bootstrap. For a new measurement use D59's original P host
setup, all evidence through D60 and `pilot/residue.md` in a disposable
copy without `pilot/residue/`:

```sh
"$PY" "$D/residue.py" collect
"$PY" "$D/residue_score.py" result
```

`residue.py:driver` replaces the D59 successor loop in a temporary
copy. `H` counts differing quiet cells before and after decay. Lines
0–7 all use the full table: bits 1, 2 and 4 select full quiet,
capture and countermove history respectively; unset bits select the
last completed state. Lines 8 and 9 take the early table with all
early or all full ordering state. D59's EE, FE, EF, FF are thus
8, 0, 9, 7. Compare the uncompressed lines, `charge`, `audits`,
`blocks`, `pooled` and `intervals`. No time-based stops.

### D62 · counting and scheduling

`dial.py` verifies the four stored replies through `dial_write.py`,
enumerates all byte arithmetic and branch choices, decodes repeating
codes, reruns the boundary comparisons and checks D39–40 coverage. The
[entry argument](pilot/dial/entry.md) and [marks](pilot/dial/marks.md)
are manual judgments. To regrade, number the lines of each decoded
`text` field starting at 1. The archive pins those judgments but
cannot derive them from the prose automatically.

### D63 · production countdown

`pulse_result.py` rechecks the linked branches and archived guest
counts, dense table fingerprints, short winner, long measurements
and gates. For a complete rerun in a disposable tree use the original
P build, records through D62, `pilot/pulse.md` and `pilot/pulse-asm.md`.
Start without `pilot/pulse/` or `d63-*` builds:

```sh
for arm in G B D Z; do
    "$PY" "$D/pulse_build.py" "$arm"
    "$PY" "$D/pulse_trace.py" "$arm"
    "$PY" "$D/pulse_check.py" "$arm"
done
"$PY" "$D/pulse_time.py" seal
for arm in G B D Z; do
    "$PY" "$D/pulse_time.py" "$arm" jit
done
"$PY" "$D/pulse_result.py" select
```

Require `candidate` D. Run `pulse_time.py D interp`, then
`pulse_rebuild.py NEW_ROOT --record` and `pulse_result.py result` in
that tree. Compare the application, D40 logical streams, callback
digest, guest counts, linked bodies, table images, resource minima,
submissions, times and decisions. The diagnostic host surrogate uses
unsigned C in place of just the two assembly instructions; linked
and guest checks cover the actual implementation.

### Interpretation

Max Plus JIT and interpreter share a timing model. Timing at scale .95
with 432,000 ticks per period is the campaign protocol. Neither a second
core nor resource-fork identity is evidence from a physical Plus. No
close-selection authority was earned by the child grader, and none of
the measured workflow comparisons had independently reserved problems
and metered end-to-end cost. The current decision remains development only.
