# Suchana Elephant v2 — evaluated academic prototype

Recommended research operating point: **confidence 0.35**, selected by F1 on the common frozen v2_r1 validation grid. Do not integrate into the live detector yet. This is not a validated standalone wildlife safety system.

## Verified training

88 epochs completed; best epoch68. Original COCO initialization SHA256 `0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1`. Best checkpoint SHA256 `f9552c116c5cd7a3b92bf12362afa5d8518cefe85027d3d92f91bac2a7a5ab1d`; last `74ff4c85f62504bb2729b74db446c74a05fa946d249a69219b1efc26d33f8e2a`.

Training package and manifest hashes verified against archived config. Requested hyperparameters match args.yaml. Tesla T4, Python3.13.18, Torch2.14.1+cu130, Ultralytics8.4.151. Best-epoch CSV precision0.81243, recall0.74189, AP50 0.808, AP50–95 0.44988. Archived post-training validation precision0.8056811661423147, recall0.747395034281878, AP50 0.8076559863281265, AP50–95 0.45064756663496874. CSV elapsed5246.39s; user-reported wall time5287.07s; validation duration field null. No fabricated precise total duration.

Data:2971 train /697 validation. Benchmarks:611 historical (development-informed),390 fresh including8 Asian images/boxes across5 locations/sequences. Original383 holdout preserved separately.

## Actual external evaluation

Both fixed and validation-selected thresholds equal0.35 for v2. All models were rerun with identical single-image batches, imgsz640, NMS IoU0.70, match IoU0.50 and confidence-ranked AP from confidence0.001. Common-validation threshold grid0.10–0.50, step0.05; lower threshold wins ties. No test tuning.

### fresh

```json
{
  "overall": {
    "n_images": 390,
    "n_positive_images": 107,
    "n_negative_images": 283,
    "n_gt_boxes": 141,
    "conf_threshold": 0.35,
    "tp": 85,
    "fp": 34,
    "fn": 56,
    "precision": 0.7143,
    "recall": 0.6028,
    "f1": 0.6538,
    "fp_images": 29,
    "fp_per_image": 0.0872,
    "negative_fp_images": 19,
    "negative_fpr": 0.0671,
    "map50": 0.6693,
    "map50_95": 0.4993
  },
  "subgroups": {
    "asian_elephant": {
      "sample_images": 8,
      "metrics": {
        "n_images": 8,
        "n_positive_images": 8,
        "n_negative_images": 0,
        "n_gt_boxes": 8,
        "conf_threshold": 0.35,
        "tp": 4,
        "fp": 0,
        "fn": 4,
        "precision": 1.0,
        "recall": 0.5,
        "f1": 0.6667,
        "fp_images": 0,
        "fp_per_image": 0.0,
        "negative_fp_images": 0,
        "negative_fpr": null,
        "map50": 0.789,
        "map50_95": 0.5082
      }
    },
    "african_elephant": {
      "sample_images": 99,
      "metrics": {
        "n_images": 99,
        "n_positive_images": 99,
        "n_negative_images": 0,
        "n_gt_boxes": 133,
        "conf_threshold": 0.35,
        "tp": 81,
        "fp": 11,
        "fn": 52,
        "precision": 0.8804,
        "recall": 0.609,
        "f1": 0.72,
        "fp_images": 10,
        "fp_per_image": 0.1111,
        "negative_fp_images": 0,
        "negative_fpr": null,
        "map50": 0.7679,
        "map50_95": 0.5675
      }
    },
    "cattle": {
      "sample_images": 58,
      "metrics": {
        "n_images": 58,
        "n_positive_images": 0,
        "n_negative_images": 58,
        "n_gt_boxes": 0,
        "conf_threshold": 0.35,
        "tp": 0,
        "fp": 10,
        "fn": 0,
        "precision": 0.0,
        "recall": 0.0,
        "f1": 0.0,
        "fp_images": 8,
        "fp_per_image": 0.1724,
        "negative_fp_images": 8,
        "negative_fpr": 0.1379,
        "map50": null,
        "map50_95": null
      }
    },
    "buffalo": {
      "sample_images": 50,
      "metrics": {
        "n_images": 50,
        "n_positive_images": 0,
        "n_negative_images": 50,
        "n_gt_boxes": 0,
        "conf_threshold": 0.35,
        "tp": 0,
        "fp": 9,
        "fn": 0,
        "precision": 0.0,
        "recall": 0.0,
        "f1": 0.0,
        "fp_images": 7,
        "fp_per_image": 0.18,
        "negative_fp_images": 7,
        "negative_fpr": 0.14,
        "map50": null,
        "map50_95": null
      }
    },
    "empty": {
      "sample_images": 149,
      "metrics": {
        "n_images": 149,
        "n_positive_images": 0,
        "n_negative_images": 149,
        "n_gt_boxes": 0,
        "conf_threshold": 0.35,
        "tp": 0,
        "fp": 2,
        "fn": 0,
        "precision": 0.0,
        "recall": 0.0,
        "f1": 0.0,
        "fp_images": 2,
        "fp_per_image": 0.0134,
        "negative_fp_images": 2,
        "negative_fpr": 0.0134,
        "map50": null,
        "map50_95": null
      }
    }
  },
  "sequence_level_recall": {
    "positive_sequences": 99,
    "detected": 71,
    "recall": 0.7171717171717171
  }
}
```

### historical

```json
{
  "overall": {
    "n_images": 611,
    "n_positive_images": 293,
    "n_negative_images": 318,
    "n_gt_boxes": 368,
    "conf_threshold": 0.35,
    "tp": 180,
    "fp": 52,
    "fn": 188,
    "precision": 0.7759,
    "recall": 0.4891,
    "f1": 0.6,
    "fp_images": 45,
    "fp_per_image": 0.0851,
    "negative_fp_images": 15,
    "negative_fpr": 0.0472,
    "map50": 0.6033,
    "map50_95": 0.4154
  },
  "subgroups": {
    "asian_elephant": {
      "sample_images": 193,
      "metrics": {
        "n_images": 193,
        "n_positive_images": 193,
        "n_negative_images": 0,
        "n_gt_boxes": 226,
        "conf_threshold": 0.35,
        "tp": 118,
        "fp": 19,
        "fn": 108,
        "precision": 0.8613,
        "recall": 0.5221,
        "f1": 0.6501,
        "fp_images": 18,
        "fp_per_image": 0.0984,
        "negative_fp_images": 0,
        "negative_fpr": null,
        "map50": 0.6957,
        "map50_95": 0.4493
      }
    },
    "african_elephant": {
      "sample_images": 100,
      "metrics": {
        "n_images": 100,
        "n_positive_images": 100,
        "n_negative_images": 0,
        "n_gt_boxes": 142,
        "conf_threshold": 0.35,
        "tp": 62,
        "fp": 17,
        "fn": 80,
        "precision": 0.7848,
        "recall": 0.4366,
        "f1": 0.5611,
        "fp_images": 12,
        "fp_per_image": 0.17,
        "negative_fp_images": 0,
        "negative_fpr": null,
        "map50": 0.5639,
        "map50_95": 0.4306
      }
    },
    "cattle": {
      "sample_images": 70,
      "metrics": {
        "n_images": 70,
        "n_positive_images": 0,
        "n_negative_images": 70,
        "n_gt_boxes": 0,
        "conf_threshold": 0.35,
        "tp": 0,
        "fp": 7,
        "fn": 0,
        "precision": 0.0,
        "recall": 0.0,
        "f1": 0.0,
        "fp_images": 7,
        "fp_per_image": 0.1,
        "negative_fp_images": 7,
        "negative_fpr": 0.1,
        "map50": null,
        "map50_95": null
      }
    },
    "buffalo": {
      "sample_images": 50,
      "metrics": {
        "n_images": 50,
        "n_positive_images": 0,
        "n_negative_images": 50,
        "n_gt_boxes": 0,
        "conf_threshold": 0.35,
        "tp": 0,
        "fp": 7,
        "fn": 0,
        "precision": 0.0,
        "recall": 0.0,
        "f1": 0.0,
        "fp_images": 6,
        "fp_per_image": 0.14,
        "negative_fp_images": 6,
        "negative_fpr": 0.12,
        "map50": null,
        "map50_95": null
      }
    },
    "empty": {
      "sample_images": 198,
      "metrics": {
        "n_images": 198,
        "n_positive_images": 0,
        "n_negative_images": 198,
        "n_gt_boxes": 0,
        "conf_threshold": 0.35,
        "tp": 0,
        "fp": 2,
        "fn": 0,
        "precision": 0.0,
        "recall": 0.0,
        "f1": 0.0,
        "fp_images": 2,
        "fp_per_image": 0.0101,
        "negative_fp_images": 2,
        "negative_fpr": 0.0101,
        "map50": null,
        "map50_95": null
      }
    }
  },
  "sequence_level_recall": {
    "positive_sequences": 211,
    "detected": 131,
    "recall": 0.6208530805687204
  }
}
```

## Recommendation and limitations

Fresh v2 F1 0.6538, AP50 0.6693 and negative FPR 6.71% outperform COCO (0.6058,0.5624,12.01%) and v1. Fresh African recall equals COCO at81/133; Asian recall4/8 vs2/8 is too small for broad claims. V2 still misses56/141 boxes, flags19/283 negative images, and worsens empty-scene FP from0 to2/149. Historical African recall62/142 is below COCO66/142. Recommend v2/0.35 for the next controlled academic prototype experiment only.

WCS visual review44/1254, all original holdout positives, is partial and nonrepresentative;1210 source annotations unreviewed, four uncertain test examples retained. Missing Nepal data, unknown Roboflow provenance/capture/IR metadata, limited Asian coverage and no continuous monitoring remain. Sequence recall is sampled burst recall; no false alarms/day, continuous event recall or latency claims. Multiple training-data changes prevent attributing improvements solely to hard negatives. Fresh comparison has now informed model selection and is not untouched evidence for future iterations.

Full three-model tables, subgroup denominators, charts, raw predictions and deterministic failure examples: `ml/results/comparison_v2/COMPARISON.md`. All protected evaluation images, labels and manifests remain unchanged. Production remains original COCO YOLO11n; no retraining or integration performed.
