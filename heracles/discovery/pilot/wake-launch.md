# D42 · Launcher correction

The first baseline launch passed the 35 isolated predicates and compiled
the observer. It then raised `TypeError: 'PosixPath' object is not
subscriptable` at `wake_data.py:201` while evaluating the **first**
argument list for `pool.submit`. No job submitted, zero search counts,
no event file or baseline record. The newly created output directory
was empty. Remove that empty directory and use `root/a` instead of
`root[a]` for the executable directory. Include this note among the
input hashes. Pre-correction `wake_data.py` SHA-256:
`dede7cce627ab7d8a208ba035c8d34acc90c404fb9c69bf09bf95aed54ef3740`.
This uses the mechanical allowance in [D42](wake.md).
