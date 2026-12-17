# Baseline vs Custom YOLO11n Comparison (`elephant_v1` frozen WCS test set, `n=611`)

> **Note:** Training validation (`elephant_v1` `val`, `n=559`: mAP50 `0.8266`, mAP50-95 `0.4512`, Precision `0.8468`, Recall `0.7549`) is kept strictly separate from these independent external WCS test metrics.

## Overall Test Metrics (`n=611`: `293` pos, `318` neg, `368` GT boxes)

| Metric | COCO Baseline (`conf=0.35`) | Custom (`conf=0.35`) | Δ (`0.35`) | Custom (`val`-selected `conf=0.5`) | Δ (`0.5`) |
|---|---:|---:|---:|---:|---:|
| Precision | 0.7682 | 0.4513 | -31.69 pp | 0.5000 | -26.82 pp |
| Recall | 0.3152 | 0.3777 | +6.25 pp | 0.3125 | -0.27 pp |
| F1 | 0.4470 | 0.4112 | -3.58 pp | 0.3846 | -6.24 pp |
| mAP@0.5 | 0.4095 | 0.3144 | -9.51 pp | 0.3144 | -9.51 pp |
| mAP@0.5:0.95 | 0.3059 | 0.1838 | -12.21 pp | 0.1838 | -12.21 pp |
| Negative FPR (`n=318`) | 0.0660 | 0.3270 | +26.10 pp | 0.2610 | +19.50 pp |

## Subgroup & Sequence Breakdown

| Subgroup / Metric | COCO Baseline (`0.35`) | Custom (`0.35`) | Δ (`0.35`) | Custom (`0.50`) | Δ (`0.50`) |
|---|---:|---:|---:|---:|---:|
| Asian elephant recall (`n=193`) | 0.2257 | 0.3363 | +11.06 pp | 0.2699 | +4.42 pp |
| Asian elephant mAP@0.5 | 0.3938 | 0.4901 | +9.63 pp | 0.4901 | +9.63 pp |
| African elephant recall (`n=100`) | 0.4577 | 0.4437 | -1.40 pp | 0.3803 | -7.74 pp |
| African elephant mAP@0.5 | 0.5733 | 0.6157 | +4.24 pp | 0.6157 | +4.24 pp |
| Empty-scene FPR (`n=198`) | 0.0000 | 0.1162 | +11.62 pp | 0.0606 | +6.06 pp |
| Cattle FPR (`n=70`) | 0.0857 | 0.6714 | +58.57 pp | 0.6000 | +51.43 pp |
| Buffalo FPR (`n=50`) | 0.3000 | 0.6800 | +38.00 pp | 0.5800 | +28.00 pp |
| Official WCS test mAP@0.5 (`n=439`) | 0.4547 | 0.2465 | -20.82 pp | 0.2465 | -20.82 pp |
| Sequence-level recall (`n=211`) | 0.3602 | 0.4645 | +10.43 pp | 0.3981 | +3.79 pp |
