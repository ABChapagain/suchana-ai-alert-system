# 05 — Model Training Results

## Elephant v1 (`ml/models/elephant_v1/MODEL_CARD.md`)
- **Weights SHA256:** `3aa6e702e3c5ea248d7ea177f0cba2baffe0400350267ce92029ed75cd8d7bc6` (`5,454,874` bytes).
- **Training Run:** Completed `95/100` epochs on Colab Tesla T4 (`5,562.89 s`), early stopping (`patience=20`), best epoch `75`.
- **Internal Roboflow `val` (`n=559`, `1,265` instances):** Precision `0.8468`, Recall `0.7549`, mAP@0.5 `0.8266`, mAP@0.5:0.95 `0.4512`.

## Elephant v2 (`ml/models/elephant_v2/MODEL_CARD.md`)
- **Weights SHA256:** `f9552c116c5cd7a3b92bf12362afa5d8518cefe85027d3d92f91bac2a7a5ab1d`.
- **Training Run:** Completed `88/100` epochs on Colab Tesla T4 (`5,246.39 s` CSV elapsed; `5,287.07 s` user-reported wall time), Python `3.13.18`, Torch `2.14.1+cu130`, Ultralytics `8.4.151`, best epoch `68`.
- **Internal `v2_r1` `val` (`n=697`):** Best-epoch CSV Precision `0.8124`, Recall `0.7419`, mAP@0.5 `0.8080`, mAP@0.5:0.95 `0.4499` (archived post-training validation: Precision `0.8057`, Recall `0.7474`, mAP@0.5 `0.8077`, mAP@0.5:0.95 `0.4506`).

> [!NOTE]
> Internal validation metrics reflect Roboflow/WCS validation splits and are strictly separate from external holdout and continuous-video metrics.
