# 13 — Limitations and Future Work

1. **No Nepal Field Footage:** Training/still-image evaluation used Roboflow and WCS (Indonesia/Kenya/Tanzania); exploratory video used Pexels stock clips.
2. **No Eligible Low-Light / IR Video:** `asian_night_001.mp4` was excluded due to unresolved `app.ytsave.to` provenance/licence and compiled scene cuts.
3. **Small Exploratory Video Sample:** Only `7` clips (`138.743s` total, `3` positive events starting at `t=0.0s`, `101.142s` negative exposure, `6/7` clips `<30s`), with `ai_assisted_unverified` annotations.
4. **Persistent False Positives:** `elephant_v2` misclassified water buffalo (`buffalo_001`), rhinoceroses (`wildlife_001`), and one forest-path sequence (`empty_001`) across consecutive frames.
5. **Unverified External Hardware/Browser Targets:** Physical Mac webcam, live RTSP camera, real Microsoft Edge Push subscription, live Push carrier delivery, and GitHub-hosted CI execution were not run in this environment.
6. **Single-Worker Architecture:** Rate limiting, cross-event cooldown, and POSIX queue locks target single-host/single-worker deployment (`--workers 1`).
7. **Prototype Status:** Suchana is an MCA academic prototype, **not** a certified standalone wildlife safety system.
8. **Future Work:** Collect licensed Nepal camera-trap/CCTV day+night video, human-verify annotations, expand hard-negative training on water buffalo/rhino, and run hosted CI + real Edge/RTSP field trials.
