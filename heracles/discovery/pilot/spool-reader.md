# D37 · One mechanical correction, before first submission

Production `build.json` `4e3cb9610e2c9b92867bac6ce68269dc7706b97198d0cc5936a13c0409d09448`.
The first boot reader, `spool_check.py`
`6e09e661ac34bbda202a1493965bdb3ca15014389ffbc85bd8ba9ed6994e1c92`,
passed its own full physical byte comparison in `inspect`. Then
`joint_check.live` line 60 compared the new **uses dictionary** with
D28's `{"direct":768,"miss":41580,"plus":3904,"minus":3668}`. By design
there is no all-pairs miss count. The new dictionary instead records 44
required promotion geometries. Adapting only `inspect` was insufficient.
No diagnostic build, short submissions or timing series yet.

Use the [locked](spool.md) correction allowance here. Adapt the enclosing
reader too; explicitly require all three unchanged counts, 44 promotions,
every physical byte and the entire original LUT/bias check. Keep the
same disk, diagnostic, gates, price and fault panel. One extra round of
initial boot/quiet-table checks; zero extra search counts.
