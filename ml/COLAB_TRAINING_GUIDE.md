# Beginner's Guide: Training Suchana `elephant_v1` on Google Colab GPU

Follow these exact steps to train the custom YOLO11n elephant detector on a free Google Colab GPU without touching your local Mac CPU.

## 1. Which ZIP file to upload
Upload this exact file from your Mac:
- **`ml/exports/suchana_elephant_v1_training.zip`** (`360.14 MB`)
- Expected SHA256: `8e2d83c5aa75a0af6d7ec2f3d2a6c8583acec24adc6b08872351f2f19cbb92a0`

## 2. Where to upload it in Google Drive
1. Open [Google Drive](https://drive.google.com).
2. In **My Drive**, create a folder named **`Suchana`** (exact spelling and capitalization).
3. Upload `suchana_elephant_v1_training.zip` directly inside **`My Drive/Suchana/`**.

## 3. Which notebook file to open
- **`ml/notebooks/train_suchana_elephant_v1.ipynb`**

## 4. How to open it in Google Colab
1. Go to [Google Colab](https://colab.research.google.com).
2. Click **File → Upload notebook** (or upload `train_suchana_elephant_v1.ipynb` into `My Drive/Suchana/` and double-click it to open with Google Colaboratory).

## 5. How to enable the GPU
1. In the Colab top menu, click **Runtime → Change runtime type**.
2. Under **Hardware accelerator**, select **T4 GPU** (or any available CUDA GPU).
3. Click **Save**.

## 6. Which cells to run
Run the notebook cells **in order from top to bottom**:
1. **Sections 2–12:** Mount Google Drive, verify GPU, install dependencies, verify the ZIP & weights checksums, extract the dataset, and preview sample boxes.
2. **Section 13 (Optional):** Leave `RUN_SMOKE_TEST = False` (or set `True` once to test 2 epochs in ~1 minute).
3. **Section 14–16:** Run the official `100`-epoch training cell.
   - *If you see a CUDA Out-Of-Memory error:* change `BATCH_SIZE = 16` to `BATCH_SIZE = 8` in Section 14 and re-run that cell.
4. **Section 18:** Run after training finishes to view `results.csv`, validation metrics, and plots.
5. **Section 19:** Run to package `suchana_elephant_v1_training_results.zip` in `My Drive/Suchana/`.

## 7. How to monitor training
- Watch the epoch progress bar under Section 14 (`Epoch 1/100 ...`, `mAP50`, `box_loss`).
- Checkpoints are saved directly to **`My Drive/Suchana/runs/elephant_v1_run1/weights/`** every 5 epochs (`best.pt` and `last.pt`).

## 8. How to resume if Colab disconnects
If your Colab session disconnects before training finishes:
1. Reconnect to a GPU runtime (**Runtime → Change runtime type → T4 GPU**).
2. Re-run **Sections 2 through 9** (mounts Drive, checks GPU, installs Ultralytics, extracts dataset).
3. Skip Section 14 and go to **Section 17**: change `RESUME_FROM_DRIVE = False` to `RESUME_FROM_DRIVE = True` and run that cell. It will resume from `last.pt` on Google Drive.
4. Once finished, run **Sections 18 and 19**.

## 9. Which result ZIP to download
From **`My Drive/Suchana/`** in Google Drive, download:
- **`suchana_elephant_v1_training_results.zip`**

## 10. Where to place the trained results in your local repository
1. Extract `suchana_elephant_v1_training_results.zip` into **`ml/models/elephant_v1/`** on your Mac (so `ml/models/elephant_v1/weights/best.pt` exists).
2. Next (after training), run custom evaluation & comparison on the frozen WCS test set:
   ```bash
   detector/.venv/bin/python -m ml.scripts.evaluate_custom --weights ml/models/elephant_v1/weights/best.pt
   backend/.venv/bin/python -m ml.scripts.compare_models
   ```
