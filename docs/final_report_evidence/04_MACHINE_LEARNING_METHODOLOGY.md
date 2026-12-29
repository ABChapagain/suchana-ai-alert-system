# 04 — Machine Learning Methodology

- **Base Architecture:** Ultralytics YOLO11n (`yolo11n.pt`, SHA256 `0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1`), `imgsz=640`, `NMS IoU=0.70`, `max_det=300`.
- **Training Hyperparameters (`v1` & `v2`, Google Colab Tesla T4):** `epochs=100`, `patience=20`, `batch=16`, `optimizer=auto`, `cos_lr=True`, `hsv_v=0.4`, `fliplr=0.5`, `flipud=0.0`, `mosaic=0.8`, `close_mosaic=10`, `seed=42`, `deterministic=True`, `amp=True` (`ml/notebooks/train_suchana_elephant_v2.ipynb`, `ml/models/elephant_v2/args.yaml`).
- **Class Mapping:** Custom models (`elephant_v1`, `elephant_v2`) map `{0: "elephant"}`; COCO baseline maps class `20: "elephant"` out of 80 classes (`detector/models.py`).
- **Operating Threshold Selection:** Common validation grid `0.10..0.50` (step `0.05`) maximizing F1 on frozen validation (`n=697` for `v2_r1`) selected `conf=0.35` for COCO and `elephant_v2`, and `conf=0.50` for `elephant_v1` (`ml/scripts/evaluate_three_models.py`).
- **Temporal Confirmation (`detector/logic.py`):** `ConfirmationWindow` requires `3` positive observations among the latest `5` distinct observations (`0.5s` minimum interval, `5.0s` max observation age), followed by `EventGate` (`30s` monotonic + SQLite-persisted cooldown).
