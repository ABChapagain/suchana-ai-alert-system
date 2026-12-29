# 06 — Model Evaluation Results (Still-Image Benchmarks)

All matched three-model comparisons (`ml/results/comparison_v2/COMPARISON.md`) ran with `imgsz=640`, `NMS IoU=0.70`, `match IoU=0.50`, `max_det=300`, single-image batches, and AP computed from `conf=0.001`.

## Fresh Holdout (`elephant_v2_r1` test, `n=390`, `107` pos / `283` neg, `141` GT boxes)
| Model | Conf | Precision | Recall | F1 | mAP@0.5 | mAP@0.5:0.95 | Neg FPR |
|---|---:|---:|---:|---:|---:|---:|---:|
| COCO YOLO11n | `0.35` | `0.6241` | `0.5887` | `0.6058` | `0.5624` | `0.4563` | `0.1201` (`34/283`) |
| `elephant_v1` | `0.35` | `0.3185` | `0.5603` | `0.4062` | `0.3619` | `0.2485` | `0.3993` (`113/283`) |
| `elephant_v1` | `0.50` | `0.3503` | `0.4894` | `0.4083` | `0.3619` | `0.2485` | `0.3428` (`97/283`) |
| **`elephant_v2`** | **`0.35`** | **`0.7143`** | **`0.6028`** | **`0.6538`** | **`0.6693`** | **`0.4993`** | **`0.0671`** (`19/283`) |

- **Fresh Subgroups (`conf=0.35`):** Asian (`n=8`, `8` boxes): `v2` recall `0.5000` (`4/8`) vs COCO `0.2500` (`2/8`); African (`n=99`, `133` boxes): both `0.6090` (`81/133`); Empty (`n=149`): `v2` FPR `0.0134` (`2/149`) vs COCO `0.0000`; Cattle (`n=58`): `v2` FPR `0.1379` (`8/58`); Buffalo (`n=50`): `v2` FPR `0.1800` (`9/50`). Sequence-level recall (`99` seq): `v2` `0.7172` (`71/99`) vs COCO `0.6162` (`61/99`).

## Historical Benchmark (`elephant_v1` test, `n=611`, `293` pos / `318` neg, `368` GT boxes)
- Matched rerun (`ml/results/comparison_v2/historical/`): COCO (`0.35`) `P=0.7643, R=0.3261, F1=0.4571, mAP50=0.4258, Neg FPR=0.0692` (`22/318`); `v1` (`0.50`) `P=0.5066, R=0.3152, F1=0.3886, mAP50=0.3299, Neg FPR=0.2547`; `v2` (`0.35`) `P=0.7759, R=0.4891, F1=0.6000, mAP50=0.6033, Neg FPR=0.0472` (`15/318`).
- Original single-run baseline (`ml/results/baseline/`, `n=611`): COCO (`0.35`) `P=0.7682, R=0.3152, mAP50=0.4095, Neg FPR=0.0660` (`21/318`).
- **Model Selection Justification:** `elephant_v2` (`0.35`) outperformed both COCO and `elephant_v1` on the fresh `390`-image holdout and historical `611`-image benchmark, motivating its selection for the prototype detector (`d1196f7`).
