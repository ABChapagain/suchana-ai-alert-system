# Train Suchana Elephant v2 in Google Colab

Local preparation is verified; Colab GPU execution remains untested for this revision. Do not train on the Mac. Original COCO detector stays the application default.

## Files to upload

- Notebook: `ml/notebooks/train_suchana_elephant_v2.ipynb`
- ZIP: `ml/exports/suchana_elephant_v2_training.zip`
- ZIP size: **580107411 bytes** (553.23 MiB).
- SHA256: **c53cae4c382593088a22bb252a9718f4e04e29d11563bfcf4a2f6d9bc88af1c8**.

This replaces the earlier 582741532-byte package. The earlier ZIP is preserved locally as `suchana_elephant_v2_training_before_r1.zip`; do not upload it for this run.

## First training run

1. In Google Drive, open `MyDrive/Suchana/`. Upload the new ZIP with the exact filename above.
2. Open https://colab.research.google.com/ → File → Upload notebook; select the v2 notebook.
3. Runtime → Change runtime type → T4 GPU (or available CUDA GPU), then Save. No purchased resources are required; free GPU availability is not guaranteed.
4. Run cells in order, allowing the Drive mount. GPU check must pass. ZIP hash, class, manifest, image counts and initial weights checks must all pass; stop if any fails.
5. Inspect the sample overlays. Keep optional smoke test false unless you want the separate 2-epoch check.
6. Run the main training cell. Outputs persist at `MyDrive/Suchana/runs/elephant_v2_run1/`. It refuses to start if that directory exists; it never writes v1 directories.
7. The resume cell defaults to false on a fresh run. Continue to validation plots and results export after training finishes.
8. Download `MyDrive/Suchana/suchana_elephant_v2_training_results.zip`. Save it locally under `ml/models/elephant_v2/` and ask Codex to import and verify it before any test evaluation.

## Interrupted training

Reconnect to a GPU runtime, mount the same Drive, then run setup cells through weight verification. **Skip the main new-training cell.** Set `RESUME_FROM_DRIVE = True` in Resume and run it; it loads `runs/elephant_v2_run1/weights/last.pt`. Continue to plots and export. A checkpoint must exist; an interruption before the first save requires a new run rather than resume.

If CUDA runs out of memory on a fresh run, set `BATCH_SIZE = 8`, preserve/rename the incomplete run directory in Drive, and restart the main training cell. Record batch8 as a deviation; do not silently compare it as identical batch16 training. Resume retains checkpoint configuration. If the results ZIP already exists, rename that previous ZIP before exporting again.

## Configuration and dependencies

Original COCO yolo11n.pt SHA256: `0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1`.

100 epochs; patience20; imgsz640; batch16; optimizer auto; cos_lr true; hsv_v0.4; fliplr0.5; flipud0; mosaic0.8; close_mosaic10; seed42; deterministic/amp/save true; save_period5; workers2; device0. Same major hyperparameters as v1.

Ultralytics8.4.151 matches successful v1. Preserve Colab's CUDA-compatible Torch instead of installing the inherited exporter's incompatible exact torch2.14.0 pin; v1 recorded torch2.14.1+cu130. Notebook records actual Torch/Python/Ultralytics/GPU versions. Installation and GPU compatibility must be verified in the actual Colab session.

The package includes original weights for this academic workflow under Ultralytics' AGPL-3.0 terms, with attribution. Source/licensing: https://www.ultralytics.com/license and https://github.com/ultralytics/ultralytics . This is not an unrestricted redistribution grant. Roboflow source attribution is in manifests; WCS is CDLA-Permissive. Do not publish the training ZIP as a new unrestricted dataset.

## Frozen data and limitations

Revision `elephant_v2_r1`: 2971 train /697 validation /390 test; tests are excluded from training ZIP. Human decisions: 6 duplicate pairs, 7 related pairs, 17 unrelated. Fifteen train/val images excluded through group isolation. Original383 holdout preserved; revised version removes one reported zebra annotation error and adds8 Asian images with8 boxes across5 locations/sequences. Seven unsuitable Asian images were not imported.

WCS review is partial:44/1254 images, all holdout positives;39 accepted,1 annotation error,3 ambiguous,1 unsure;1210 unreviewed. Four ambiguous/unsure holdout examples remain included. No claim of representative sampling or exhaustive annotation correctness. Other limitations include missing Nepal data, limited Asian coverage, unknown capture/IR metadata and no continuous-monitoring evaluation. Multiple dataset changes confound attribution to hard negatives alone. Suchana remains an academic prototype, not a validated standalone wildlife safety system.

After training, `python -m ml.scripts.evaluate_three_models --benchmark historical --v2-weights ml/models/elephant_v2/weights/best.pt --out-dir ml/results/three_models_historical_r1` prepares the historical comparison; use `--benchmark fresh` and a distinct output directory for the frozen390 holdout only after checkpoint import. Common validation selects thresholds; tests never do. Do not run these commands before training completes.
