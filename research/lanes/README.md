# All weights installed directly from the floppy

27 December 2026 · [Plan](plan.md) · [Integer model format and packing](complete.py) · [Installer](disk.py)

**The 256-level input codebook is optional on this disk.** The minimal runtime has room on the floppy for the final 16-bit piece-square increments in the exact order the processor uses, plus all the output curves. The inputs and outputs occupy their original places in RAM. The additional permanent cost for the loader is **80 bytes**. The 800 KiB disk has **61,952 whole-sector bytes free**, the heap 318,898, with 1 MiB TT, move-difference tables and the third capture bank still present. The 631,024-byte full model consists of 16 bytes of output bias, 224 bytes of input bias, 458,752 bytes of readout and 172,032 bytes of signed inputs.

The startup writes both source biases before calling the guarded initializer. This also initializes saved views with the correct starting sums. It then installs the packed output table and input increments before ordinary move differences are built. The host interchange format keeps ordinary training order. The guest explicitly accounts for the lane permutation, different scales, sign reversal in a backward tile, the upper-lane adjustment and the low-word borrow. Unused pawn ranks are zero. Range checks use the new inputs and the existing schedule.

| Model | Disk SHA-256 | 299 searches: counts / ticks | Guest counts/s |
|---|---|---:|---:|
| [Identity](identity-jit-suite.jsonl.gz) | `0170ecd5edccc651b6aeb427de13bc17411b515e49d5240821d954540aabca11` | 20,748,433 / 1,393,027 | 893.67 |
| [Altered hidden sums](test-jit-suite.jsonl.gz) | `e4462c40118cad557ab7519ec2715f206c5d077d73452d555096a5dc87eae3ac` | 20,748,438 / 1,394,192 | 892.92 |

The identity host reproduced all 11,972 iteration traces and submissions. Every individual guest search at identity matched the minimal disk's tick count. For both models, on both JIT and interpreter, I checked all live bytes of the two sets of weights and all biases, 65 static scores and 65 searches at 16,384. The deliberately altered inputs changed **35** static scores and **21** pilot moves, then **67** of the longer 299 searches' submitted moves. The output table and its biases were identical between the two. Every changed submission matched the incremental host at the same work. This establishes a platform for experiments in learned inputs. No playing advantage is expected of the deliberately perturbed fixture.

```sh
python -B research/lanes/complete.py
python -B research/lanes/disk.py identity test
python -B research/lanes/check.py identity test --control
python -B research/lanes/check.py identity test --cores jit --suite
```

Use the [readout build prerequisites](../readout/README.md). The local disk template is reused without recompression when only weights change. `--save` on `check.py` requires fresh result paths.
