
## Frozen human-review revision elephant_v2_r1 — 2026-12-19

Original datasets and manifests remain untouched. Revised manifests use v2_r1_ prefix; processed root is data/processed/elephant_v2_r1. Human decisions are snapshotted in results/v2_r1/human_review_snapshot.json.

30 pairs: 6 duplicates, 7 related, 17 unrelated (10 inherited), 0 uncertain. Excluded conflicting train/val location groups; train side takes precedence for exclusion in train/val conflicts. 3 train and 12 val images excluded. One original test image excluded only in revision: human reported zebra labelled elephant. Four ambiguous/unsure test images retained, not removed for difficulty.

8 Asian images with 8 human boxes across 5 locations/sequences added; 7 marked unsuitable excluded. Original pending labels preserved. Revision labels normalize an edge-rounding error without changing intended geometry (inward adjustment at approximately 1e-8). Human Annotated decisions establish recorded completeness, not independent expert relabelling.

WCS visual review: 44/1254 (39 Correct, 1 incorrect box, 3 ambiguous/unsuitable, 1 unsure); 1210 unreviewed. All reviewed WCS images were in the fresh holdout elephant-positive category. This is not representative sampling. Automated format checks pass; unreviewed labels rely on WCS source annotations. Completeness and negative correctness cannot be guaranteed. User accepts no further exhaustive review.

Missing Nepal camera-trap data, limited Asian coverage, unknown Roboflow provenance/capture conditions and IR metadata, and no continuous-monitoring evaluation remain limitations. Multiple dataset changes prevent attributing future changes exclusively to hard negatives. Academic prototype, not a validated standalone wildlife safety system.

Final split counts:
```json
{
  "train": {
    "images": 2971,
    "positive": 1906,
    "negative": 1065,
    "boxes": 3068,
    "species": {
      "unknown": 1491,
      "none": 1065,
      "african_elephant": 287,
      "asian_elephant": 128
    },
    "roles": {
      "roboflow_elephant": 1787,
      "roboflow_negative": 506,
      "african_elephant": 119,
      "buffalo": 109,
      "cattle": 178,
      "confusable_eland": 29,
      "confusable_oryx": 21,
      "confusable_rhino": 25,
      "empty": 197
    },
    "sources": {
      "achyuts-workspace-83r3p/elephant-detection-cxnt1-s0fqn": 1928,
      "achyuts-workspace-83r3p/elephants-0e4tp-vdnfo": 296,
      "achyuts-workspace-83r3p/elephant-in-night-uebd3": 69,
      "lila/wcs-camera-traps": 678
    },
    "known_locations": 306,
    "known_sequences": 676
  },
  "val": {
    "images": 697,
    "positive": 498,
    "negative": 199,
    "boxes": 1226,
    "species": {
      "unknown": 415,
      "none": 199,
      "african_elephant": 60,
      "asian_elephant": 23
    },
    "roles": {
      "roboflow_elephant": 467,
      "roboflow_negative": 52,
      "african_elephant": 31,
      "buffalo": 33,
      "cattle": 48,
      "confusable_eland": 9,
      "confusable_oryx": 9,
      "confusable_rhino": 5,
      "empty": 43
    },
    "sources": {
      "achyuts-workspace-83r3p/elephant-detection-cxnt1-s0fqn": 451,
      "achyuts-workspace-83r3p/elephants-0e4tp-vdnfo": 52,
      "achyuts-workspace-83r3p/elephant-in-night-uebd3": 16,
      "lila/wcs-camera-traps": 178
    },
    "known_locations": 75,
    "known_sequences": 178
  },
  "test": {
    "images": 390,
    "positive": 107,
    "negative": 283,
    "boxes": 141,
    "species": {
      "african_elephant": 99,
      "none": 283,
      "asian_elephant": 8
    },
    "roles": {
      "african_elephant": 99,
      "buffalo": 50,
      "cattle": 58,
      "confusable_eland": 26,
      "empty": 149,
      "asian_elephant": 8
    },
    "sources": {
      "lila/wcs-camera-traps": 390
    },
    "known_locations": 123,
    "known_sequences": 381
  }
}
```
