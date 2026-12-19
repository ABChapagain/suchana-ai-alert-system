# V2 leakage review

Codex inspected the existing 27-pair composite on 2026-12-19. Decisions and paths are in `v2_perceptual_match_review.csv`; numbered comparisons are in `v2_qc/pair_review/`.

- Confirmed duplicates: 0 established.
- Confirmed related pairs: 0 established.
- Unrelated: 10 (P01, P02, P07, P10, P11, P12, P13, P16, P18, P24).
- Uncertain: 17. This is not evidence of zero leakage.

All candidates cross protected dataset boundaries. Uncertain training/validation-to-test candidates remain **training integrity blockers**. No images or groups were excluded; manifests and both test sets are preserved. The existing ZIP need not change for this batch, but must not be used to start training while these blockers remain. Confirmed leakage in subsequent review will require versioned exclusion manifests and a new ZIP.

RGB mean absolute error uses 64×64 resized RGB images on the 0–255 scale. Low error in dark images does not prove duplication. Location and sequence identifiers are included as supporting metadata, not proof of independence. Composite review does not certify annotations or image suitability.

## Human review order

1. Open each uncertain pair listed in the CSV using its numbered comparison, then inspect both original images at full resolution. Record reviewer, decision and concrete reason in the CSV. Similar dark frames should remain uncertain if scene identity cannot be established.
2. Review all 24 holdout sheets under `v2_qc/holdout_sheets/`, mapping to `systematic_review.csv`. Check every elephant box and every alleged negative. Zoom into originals; sheets alone are insufficient for small or dark subjects.
3. Review all new train/validation elephant positives, then cattle, buffalo, empty scenes and other confusable wildlife using the CSV IDs and processed manifest paths.
4. Keep ambiguous entries pending. Do not convert an empty annotation file into a claim that no elephant is present.

All 1,254 WCS systematic-review rows are pending human review. Earlier 64 sampled-review designations were mechanically assigned and are not independently substantiated. Automated format validation is separate from semantic verification. The additional 15 Asian images remain outside the holdout.

## Expanded automated checks

All v2 cross-split pairs were rescanned using dHash <= 6 AND aHash <= 6: 13 candidates, including 3 additional candidates beyond the original 27. These additional candidates remain pending and also block certification. See `v2_cross_split_hash_scan.json`. No cross-boundary exact SHA256, recorded pixel hash, known location or known sequence intersections were found, including comparisons with historical test. Unknown metadata is excluded from location/sequence checks.

All 8 manifest checksums and all 8,390 v1/v2 image-file and source-specific pixel checksums match. Pixel hashing follows each original generator (Roboflow includes dimensions/RGB prefix; WCS uses raw RGB). Both v1 best.pt and last.pt match the returned training archive. 73 tracked v1 model/evaluation artifacts match recovery commit 1a31d00. The archive itself is a local reference, not an independent external attestation.
