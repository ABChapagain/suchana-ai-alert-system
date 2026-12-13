# Suchana web migration · 2026-12-13

FastAPI now serves a responsive browser dashboard at /. The native client and emulator harness have been retired. The web client shares the existing API, MongoDB records, JWT login and detector. No frontend build is required.

Chrome verified a synthetic alert through the authenticated socket, protected image, details, acknowledgement, history, settings persistence and logout. See [testing](docs/testing.md) for reproduction and [setup](README.md) for launch commands.

Keep one server worker for in-process broadcasts. Sessions use sessionStorage and live alerts require an open tab. A real elephant webcam demonstration and custom model training remain pending.
