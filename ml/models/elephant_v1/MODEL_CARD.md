# Model Card — Suchana `elephant_v1` (YOLO11n)

> **Status:** Trained on Google Colab (Tesla T4, `95` epochs) and evaluated on the frozen `611`-image WCS external test set. **Recommendation: DO NOT deploy `elephant_v1` to the live detector** because negative false-positive rates on cattle (`60.0%`–`67.1%`) and buffalo (`58.0%`–`68.0%`) are substantially worse than the COCO YOLO11n baseline (`8.6%` cattle, `30.0%` buffalo).

## 1. Model Name and Version
- **Model:** `suchana-elephant-v1` (fine-tuned `yolo11n.pt`, `best.pt` SHA256 `3aa6e702e3c5ea248d7ea177f0cba2baffe0400350267ce92029ed75cd8d7bc6`, `5,454,874` bytes)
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
- Fine-tuned from COCO-pretrained `yolo11n.pt` (SHA256 `0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1`) on Google Colab (`ml/notebooks/train_suchana_elephant_v1.ipynb`).
- Grouped `train`/`val` split (`seed=42`, `2,016` groups, `0` cross-split groups).
- Completed `95` of `100` planned epochs (early stopping `patience=20`; `best.pt` selected at epoch `75`; `5,562.89 s`).
- **Internal Roboflow validation (`n=559`, `1,265` instances):** Precision `0.8468`, Recall `0.7549`, mAP@0.5 `0.8266`, mAP@0.5:0.95 `0.4512`. *(Distinct from external WCS test metrics below.)*

## 6. Hyperparameters
`epochs=100`, `patience=20`, `imgsz=640`, `batch=16`, `optimizer=auto`, `cos_lr=True`, `hsv_v=0.4`, `fliplr=0.5`, `flipud=0.0`, `mosaic=0.8`, `close_mosaic=10`, `seed=42`, `deterministic=True`, `amp=True`, `save_period=5`, `workers=2`.

## 7. Hardware and Software
- **Training hardware:** Google Colab Tesla T4 GPU (`5,562.89 s`)
- **Software:** Python `3.13.18`, PyTorch `2.14.1+cu130`, Ultralytics `8.4.151` (training); Python `3.12`, PyTorch `2.14.0`, Ultralytics `8.4.151` (CPU evaluation)

## 8. Measured Performance (Frozen WCS External Test Set, `n=611`)
| Model | Precision | Recall | F1 | mAP@0.5 | mAP@0.5:0.95 | Negative FPR |
|---|---:|---:|---:|---:|---:|---:|
| COCO YOLO11n baseline (`conf=0.35`) | `0.7682` | `0.3152` | `0.4470` | `0.4095` | `0.3059` | `0.0660` |
| Custom `elephant_v1` (`conf=0.35`) | `0.4513` | `0.3777` | `0.4112` | `0.3144` | `0.1838` | `0.3270` |
| Custom `elephant_v1` (`val`-selected `conf=0.50`) | `0.5000` | `0.3125` | `0.3846` | `0.3144` | `0.1838` | `0.2610` |

## 9. Species-Specific & Negative Subgroup Results
- **Asian elephant (`n=193`, `226` GT boxes):**
  - Baseline (`0.35`): Recall `0.2257`, mAP@0.5 `0.3938`
  - Custom (`0.35` / `0.50`): Recall `0.3363` / `0.2699`, mAP@0.5 `0.4901` (`+9.63 pp`)
- **African elephant (`n=100`, `142` GT boxes):**
  - Baseline (`0.35`): Recall `0.4577`, mAP@0.5 `0.5733`
  - Custom (`0.35` / `0.50`): Recall `0.4437` / `0.3803`, mAP@0.5 `0.6157` (`+4.24 pp`)
- **Negatives (`n=318`):**
  - Empty (`n=198`): Baseline FPR `0.0000` vs Custom `0.1162` (`0.35`) / `0.0606` (`0.50`)
  - Cattle (`n=70`): Baseline FPR `0.0857` vs Custom `0.6714` (`0.35`) / `0.6000` (`0.50`)
  - Buffalo (`n=50`): Baseline FPR `0.3000` vs Custom `0.6800` (`0.35`) / `0.5800` (`0.50`)
- **Official WCS `test` subset (`n=439`):** Baseline mAP@0.5 `0.4547` vs Custom `0.2465` (`-20.82 pp`).
- **WCS burst sequence-level recall (`211` positive sequences):** Baseline `0.3602` (`76/211`) vs Custom `0.4645` (`98/211` at `0.35`) / `0.3981` (`84/211` at `0.50`).

## 10. Known Failure Conditions
- While single-class fine-tuning improved elephant-only mAP@0.5 (`0.5394` vs `0.4623` on positive images), training without wildlife hard negatives caused `elephant_v1` to misclassify cattle (`60%–67%` FPR) and buffalo (`58%–68%` FPR) as elephants.

## 11. Limitations
- **No Nepal camera-trap images:** WCS Asian elephants are from Indonesia; Roboflow locations are unknown.
- **Roboflow provenance & negative quality:** Site/camera/event/day/night/IR metadata are unavailable; `984` training frames (`31.2%`) come from one broadcast video sequence; `50` uncertain near-duplicate pairs cross `train`/`val`; `558` Roboflow empty-label negatives are mostly indoor/human background scenes rather than wildlife negatives.
- **Sampled annotation review:** Visual QC of WCS boxes/negatives (`16` per sheet) and Roboflow negatives (`16`) was sampled, not exhaustive.
- **Infrared & continuous monitoring:** IR performance is unestablished; continuous-monitoring event recall, alert latency, and false alarms per hour/day require legally available recorded video with known duration.

## 12. Ethical and Safety Considerations
- Suchana is an **academic prototype**, not a certified or standalone life-safety system. Human-wildlife conflict mitigation requires redundant physical/community safeguards and site-specific field validation.
