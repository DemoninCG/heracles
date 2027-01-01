# Can the engine defer the second reading and still give the same answers?

09:03 UTC · after measuring the [monotone bands](bands-plan.md) and seeing the first two modeled-price game results (S always 63.28%; first board selector 27.73%). A board can receive several different comparisons, including in another iteration. Classifying it irrevocably at the first cache miss can spend too early or leave a later decision without the desired reading.

Use the [binary-output convention](../live/binary-plan.md) for Q writes read in Q. H remains in the original cache; no second judgment on main reads or entries produced in main search. Add **one signed byte** per original slot. Zero on a main write, unknown (−128) on a Q write. When a Q reader needs the expensive score for the first time, acquire the current-board score, clamp it to `[H+l,H+u]`, and save the correction (−127 to 127). The pair of offsets depends on cheap state alone. If `l=u` no payment is needed. Answer all scouts by the nearest score to H giving the chosen bit, open windows by the exact clipped score. The [interval theorem](monotone.md) identifies precisely which scout questions can be answered before acquisition. The full extra array costs 128 KiB, within the 68000 prototype's free heap, with indexing and invalidation to be priced too.

Verify the algorithm on all 512 exposed development positions against eager acquisition at each Q write, both with the same projection and without timing charges. Log every case where deferral changed the response, checking changes of board key, H or halfmove clock. A cold diagram with different halfmove clocks can have different S scores; for Guard only piece placement, mover and H matter. Retain the exact writer input as a host-only diagnostic if necessary. Also check a fixed zero band against H and audit all byte values. Verify every direct comparison and charge on independently reconstructed windows. Price each Q evaluation read and each main neural write at 1/32 of an ordinary count for routing. Pay 16 additional counts for S, 33/32 for Guard and 25/32 for Risk only at actual acquisitions, stopping at the next entry. In eager comparisons charge all nondegenerate Q writes even when the first threshold can already be answered.

Test constant bands ±32, ±64 and ±127, plus the fitted 256-cell bands below. Apply the tables for phase >6 including gaps outside the narrow sample. They define the same score for every question on a board. In phase ≤6 use ±64 as a common fallback unless the table is constrained to no purchases, then use zero. Compare `keep` (containing H) and `free` (allowed to change H even without a query). The first mechanism experiment will use the constant 64 band and a free table at the same local price used for the corresponding game screen.

| Evaluator | Loss | Hundredths per purchase | Bands |
|---|---|---:|---|
| S | with H captures | 10 | keep, free |
| S | static | 20 | keep |
| Guard | with H captures | 2 | keep, free |
| Guard | static | 5 | keep, free |
| Both | each | — | cheap, no purchases |

For games, start with the constant 64 at each evaluator (priced lazy and eager), S with H-capture objective `keep` and `free`, Guard with static `keep` and `free`, and the no-purchase controls. Use the same 256-pair `screen` protocol as the [first comparison](plan.md). Compare to H, using the same method throughout, first Q, and one another on common starts. Follow-up nominations will be identified separately. Do not convert synthetic costs into an actual playing strength.
