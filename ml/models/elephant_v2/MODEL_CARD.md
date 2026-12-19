# Suchana Elephant v2 — training pending

Academic prototype, not a validated standalone wildlife safety system. No v2 performance metrics exist yet. Production remains the COCO YOLO11n baseline.

Training data: elephant_v2_r1, 2971 train /697 validation. Revised holdout: 390 images, including 8 Asian-elephant images/boxes; original 383-image holdout retained. Historical 611-image benchmark is development-informed for v2. See results/v2_r1/summary.json and REVIEW_AND_FREEZE.md for exact provenance, exclusions and checksum freeze.

Initialize from original COCO yolo11n.pt SHA256 `0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1`, never v1 best.pt. 100 epochs, patience20, imgsz640, batch16, optimizer auto, cos_lr true, hsv_v0.4, fliplr0.5, flipud0, mosaic0.8, close_mosaic10, seed42, deterministic/amp/save true, save_period5, workers2. Ultralytics8.4.151; retain Colab CUDA torch and record exact version (v1 used2.14.1+cu130).

Limitations: 44/1254 WCS images visually reviewed, all holdout positives, not representative. 1210 unreviewed rely on source annotations; annotation completeness/negative correctness are not guaranteed. Limited Asian sample and locations; missing Nepal data, unknown Roboflow provenance/capture/IR conditions, no continuous-monitoring evaluation. Multiple simultaneous data changes prevent causal attribution to hard negatives alone. Unknown group metadata limits leakage claims to performed checks. Do not tune using either test set.

Training duration, epochs completed, checkpoint checksums, validation/test metrics and deployment recommendation: PENDING actual Colab training and subsequent evaluation.
