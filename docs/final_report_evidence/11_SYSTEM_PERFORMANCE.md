# 11 — System Performance

- **Real-Time Paced Video Playback (`ml/results/video_evaluation/realtime_performance.json`):**
  - Environment: `macOS-26.4.1-arm64`, Python `3.12.14`, PyTorch `2.14.0`, Ultralytics `8.4.151`, `mps`, `imgsz=640`, `elephant_v2`.
  - Throughput: `3,873` frames across `138.743s` source video in `139.019s` wall time (`27.86` processing FPS, `267` inference observations at `0.5s` cadence).
  - Inference latency (`n=267`): `min=18.669 ms`, `median=22.224 ms`, `mean=26.628 ms`, `max=674.462 ms` (warm-up).
  - End-to-end frame processing (`n=267`): `min=36.512 ms`, `median=69.071 ms`, `mean=71.675 ms`, `max=731.459 ms`.
- **Controlled End-to-End Pipeline (`ml/results/video_evaluation/e2e_experiment_summary.json`):**
  - Video `asian_day_002.mp4` -> `Outbox` -> FastAPI -> `mongod` -> `NotificationWorker` -> mocked `webpush`: `1` event accepted (`bd51db95-d863-41bd-96c6-0eceb77d44f8`), `1` detection, `1` alert, `1` notification job (`alert_to_job_ms = 0.0 ms`), `1` mocked Push completed (`job_to_mocked_push_ms = 8.0 ms`), `0` pending/rejected.
- **Note:** Mocked Push acceptance latency measures local HTTP/worker dispatch only, not real-world carrier delivery or human notification display.
