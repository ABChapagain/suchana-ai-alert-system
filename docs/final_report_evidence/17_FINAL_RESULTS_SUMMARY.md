# 17 — Final Results Summary

| Evaluation | Dataset / Scope | Selected `elephant_v2` (`0.35`) | COCO Baseline (`0.35`) | Key Takeaway |
|---|---|---|---|---|
| **Fresh Still-Image Holdout** | `elephant_v2_r1` test (`n=390`, `141` boxes) | `P=0.7143`, `R=0.6028`, `F1=0.6538`, `mAP50=0.6693`, `Neg FPR=0.0671` | `P=0.6241`, `R=0.5887`, `F1=0.6058`, `mAP50=0.5624`, `Neg FPR=0.1201` | `v2` outperformed COCO & `v1` |
| **Historical Still-Image** | `elephant_v1` test (`n=611`, `368` boxes) | `P=0.7759`, `R=0.4891`, `F1=0.6000`, `mAP50=0.6033`, `Neg FPR=0.0472` | `P=0.7643`, `R=0.3261`, `F1=0.4571`, `mAP50=0.4258`, `Neg FPR=0.0692` | `v2` outperformed COCO & `v1` |
| **Exploratory Continuous Video** | `7` Pexels clips (`138.743s`, `3` GT, `101.142s` neg) | `Recall=1.0` (`[0.2924, 1.0]` CP), `Prec=0.5000`, `F1=0.6667`, `FA=3` (`106.78/hr`) | `Recall=1.0`, `Prec=0.7500`, `F1=0.8571`, `FA=1` (`35.59/hr`) | COCO had fewer FAs on this small set |
| **Real-Time Playback** | `macOS arm64` `mps`, `imgsz=640`, `3,873` frames | `27.86 FPS`, median inference `22.224 ms`, median E2E `69.071 ms` | — | Real-time cadence feasible on Mac |
| **Controlled E2E System** | `asian_day_002.mp4` -> `Outbox` -> `mongod` -> mocked Push | `1` accepted -> `1` detection -> `1` alert -> `1` job -> `1` Push (`8.0 ms`) | — | Zero lost or duplicate records |
| **Software Test Suite** | Full `pytest` + `ruff` + JS + preservation | `211 passed`, `0 failed`, `4,058` labels & `4,058` images verified | — | Prototype software verified |
