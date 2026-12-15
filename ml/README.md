# Custom elephant model workflow

Public dataset intake: place the original Roboflow YOLO11 ZIP in `ml/data/raw/roboflow/primary/`; keep it zipped for the next import phase. Supplementary exports have separate `species/` and `night/` folders. No dataset has been incorporated or model trained.

Start with the [data plan](DATA_PLAN.md) for candidate sources, permission status, Asian elephant coverage, hard negatives and site/event split rules. See [revision progress](../REVISION_PROGRESS.md) for the audit and phased implementation status.

The [dataset manifest schema and commands](data/manifests/README.md) describe the actual inventory. Generate counts with `backend/.venv/bin/python ml/scripts/dataset_summary.py`; the initial header-only manifest produces zero records, not model metrics.

No dataset is supplied, no custom weights exist, and no training or evaluation scores are claimed. The running development detector uses official COCO-pretrained YOLO11n. This is distinct from later fine-tuning on your own single-class dataset.

## Collect and annotate

Use your own photographs with permission or images explicitly licensed for your intended use. Record source URL, author, license, date, location if appropriate, and any restrictions in a dataset manifest. Publicly visible does not mean reusable. Do not scrape or download an unreviewed dataset automatically. Avoid identifiable people and sensitive wildlife locations in published examples.

Annotate using a tool such as CVAT or Label Studio, export YOLO object-detection labels, and review every box. The class is `0 elephant`. A label file shares the image stem and contains one line per elephant:

```text
0 0.50 0.45 0.40 0.60
```

Columns: class index, box center x, center y, width, height. Coordinates are divided by image width/height into 0–1. Boxes must stay within the image. Use an empty label file for a reviewed negative image, not an unannotated elephant. Include varied distance, occlusion, lighting, vegetation and backgrounds, plus hard negatives such as cattle and rocks.

```text
dataset/
  images/{train,val,test}/
  labels/{train,val,test}/
  data.yaml
```

Split by source video, capture session, location and individual where practical **before augmentation**. Adjacent video frames and near-duplicates must stay in one split. A starting ratio such as 70/20/10 is a planning choice, not an assertion about dataset size. Remove exact duplicates and manually review visually similar images. Keep the test set sealed during tuning. Do not augment validation/test images into training. Prefer realistic changes in exposure, scale and orientation; inspect augmented examples for impossible elephant appearances.

## Validate and train

From the repository root, after populating all splits:

```sh
detector/.venv/bin/python ml/scripts/validate_dataset.py ml/dataset
detector/.venv/bin/python ml/scripts/train.py --data ml/dataset/data.yaml --device mps --batch 8
```

An empty repository dataset intentionally fails validation. The validator checks unreadable files, exact duplicates across all splits, labels, normalized coordinates and orphan labels. The CLI now also checks the dataset manifest, image/annotation consistency and known site/camera/video/event split overlap. See the manifest guide for schema and commands. Unknown group metadata, near-duplicates and inaccurate boxes still require manual review; the legacy training-script call without a manifest checks files/labels only.

For Colab, open [train_elephant_yolo.ipynb](notebooks/train_elephant_yolo.ipynb), enable a GPU runtime, place your dataset on Drive, set its path, and execute the cells. Reduce batch size if GPU memory runs out. Keep the generated package-version record with the experiment. Do not train during the first system demonstration unless you have a prepared dataset.

## Evaluate and integrate

Use validation precision, recall, mAP@0.5 and mAP@0.5:0.95 for model selection. After decisions are frozen, evaluate the held-out test split once. Save actual metric outputs, confusion matrix, PR curve, training curves and predictions. Filenames can vary by Ultralytics version; inspect the run directory. A detection confidence score is not model accuracy. A blank-frame smoke test is not an accuracy study.

Copy the resulting `weights/best.pt` to `detector/model/best.pt`, set `YOLO_MODEL_PATH=model/best.pt`, and optionally set `ALLOW_PRETRAINED_FALLBACK=false`. The detector resolves `elephant` from model names for both COCO and single-class models. Use only trusted `.pt` files. Record the model version, dataset provenance, split strategy, hardware, training arguments and limitations in your report.

Primary references: [YOLO11](https://docs.ultralytics.com/models/yolo11/), [training](https://docs.ultralytics.com/modes/train/), [validation](https://docs.ultralytics.com/modes/val/), [YOLO dataset format](https://docs.ultralytics.com/datasets/detect/).
