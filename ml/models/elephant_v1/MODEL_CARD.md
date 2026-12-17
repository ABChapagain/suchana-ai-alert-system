# Model Card — Suchana `elephant_v1` (YOLO11n)

> **Status:** Template prepared prior to Colab GPU training. Measured custom-model metrics remain **[PENDING]** until training and `evaluate_custom.py` are completed.

## 1. Model Name and Version
- **Model:** `suchana-elephant-v1` (fine-tuned `yolo11n.pt`)
- **Target class:** `0: elephant` (single-class detector)
- **Dataset version:** `elephant_v1`

## 2. Intended Use
- Academic prototype for early-warning elephant detection on camera/video feeds relevant to Nepal.
- **Not a validated standalone human-wildlife life-safety system.**

## 3. Dataset Sources and Licences
- **Training & validation (`3,713` images, CC BY 4.0):**
  - `achyuts-workspace-83r3p/elephant-detection-cxnt1-s0fqn` (`3,280` images)
  - `achyuts-workspace-83r3p/elephants-0e4tp-vdnfo` (`348` images)
  - `achyuts-workspace-83r3p/elephant-in-night-uebd3` (`85` images)
- **Independent external test (`611` images, CDLA-Permissive):**
  - WCS Camera Traps (LILA BC): `193` Asian elephant (`elephas maximus`, Indonesia), `100` African elephant (`loxodonta africana`, Kenya/Tanzania), `198` empty, `70` cattle (`bos taurus`), `50` buffalo (`syncerus caffer`). Kept completely out of training.

## 4. Dataset Composition
- `train`: `3,154` images (`2,648` positive, `506` empty-label negative)
- `val`: `559` images (`507` positive, `52` empty-label negative)
- `test`: `611` images (`293` positive, `318` negative across `153` WCS locations / `509` sequences)

## 5. Training Methodology
- Fine-tuned from COCO-pretrained `yolo11n.pt` (SHA256 `0ebbc80d4a7680d4a7680d4a7680d4a7680d4a7680d4a7680d4a7680d4a7680d4`) on Google Colab GPU (`ml/notebooks/train_suchana_elephant_v1.ipynb`).
- Grouped `train`/`val` split (`seed=42`, `2,016` groups, `0` cross-split groups).

## 6. Hyperparameters
`epochs=100`, `patience=20`, `imgsz=640`, `batch=16`, `optimizer=auto`, `cos_lr=True`, `hsv_v=0.4`, `fliplr=0.5`, `flipud=0.0`, `mosaic=0.8`, `close_mosaic=10`, `seed=42`, `deterministic=True`, `amp=True`, `save_period=5`, `workers=2`.

## 7. Hardware and Software
- **Training hardware:** `[PENDING — record Colab GPU model, duration, completed epochs]`
- **Software:** Ultralytics `8.4.151`, PyTorch `2.14.0`

## 8. Measured Performance (Frozen WCS External Test Set, `n=611`)
| Model | Precision | Recall | F1 | mAP@0.5 | mAP@0.5:0.95 | Negative FPR |
|---|---:|---:|---:|---:|---:|---:|
| COCO YOLO11n baseline (`conf=0.35`) | `0.7682` | `0.3152` | `0.4470` | `0.4095` | `0.3059` | `0.0660` |
| Custom `elephant_v1` (`conf=0.35`) | `[PENDING]` | `[PENDING]` | `[PENDING]` | `[PENDING]` | `[PENDING]` | `[PENDING]` |
| Custom `elephant_v1` (`val`-selected `conf`) | `[PENDING]` | `[PENDING]` | `[PENDING]` | `[PENDING]` | `[PENDING]` | `[PENDING]` |

## 9. Species-Specific & Negative Subgroup Results
- **Baseline:** Asian elephant (`n=193`) Recall `0.2257`, mAP@0.5 `0.3938`; African elephant (`n=100`) Recall `0.4577`, mAP@0.5 `0.5733`; Empty (`n=198`) FPR `0.0000`; Cattle (`n=70`) FPR `0.0857`; Buffalo (`n=50`) FPR `0.3000`.
- **Custom `elephant_v1`:** `[PENDING]`

## 10. Known Failure Conditions
- Baseline exhibits high false positives on African buffalo (`30%` FPR) and low recall on occluded/low-light forest Asian elephants (`22.6%`). Custom-model failure conditions will be updated after evaluation.

## 11. Limitations
- **No Nepal camera-trap images:** WCS Asian elephants are from Indonesia; Roboflow locations are unknown.
- **Roboflow provenance:** Site/camera/event/day/night/IR metadata are unavailable; `984` training frames (`31.2%`) come from one broadcast video sequence; `558` Roboflow empty-label negatives are mostly indoor/human background scenes.
- **Infrared & continuous monitoring:** IR performance is unestablished; continuous-monitoring event recall, alert latency, and false alarms per hour/day still require legally available recorded video with known duration.

## 12. Ethical and Safety Considerations
- Suchana is an **academic prototype**, not a certified or standalone life-safety system. Human-wildlife conflict mitigation requires redundant physical/community safeguards and site-specific field validation.
