# Suchana web migration · 2026-12-13

FastAPI now serves a responsive browser dashboard at /. The native client and emulator harness have been retired. The web client shares the existing API, MongoDB records, JWT login and detector. No frontend build is required.

Chrome verified a synthetic alert through the authenticated socket, protected image, details, acknowledgement, history, settings persistence and logout. See [testing](docs/testing.md) for reproduction and [setup](README.md) for launch commands.

Keep one server worker for in-process broadcasts. Sessions use sessionStorage and live alerts require an open tab. A real elephant webcam demonstration and custom model training remain pending.

## Dashboard monitoring
Added authenticated on-demand webcam frames, local timestamps and opt-in Web Audio chimes. 29 tests passed including Chrome synthetic preview and alert flow. Physical audio output remains a manual check.

Dashboard camera control passed 30 tests including Chrome. Local webcam verification confirmed active capture, disabled monitoring with no frame, then active capture with a fresh frame. Backend permission now expires after six seconds without renewal.

Live alert dialogs now show per-frame counts, numbered boxes, confidence and image dimensions. Counts do not identify unique animals across events. Chrome synthetic two-box workflow and full suite passed (30 tests). Real multi-elephant accuracy remains unverified.

Installable PWA and opt-in Web Push added. 31 tests passed. Checked signing and encryption with simulated transport. Physical device delivery and notification sound require a permitted browser and live provider test.
