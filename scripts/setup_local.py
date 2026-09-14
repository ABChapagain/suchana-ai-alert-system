"""Generate local configuration without displaying or overwriting secrets."""

import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    backend = ROOT / "backend/.env"
    detector = ROOT / "detector/.env"
    if not backend.exists():
        jwt_secret, detector_key = secrets.token_urlsafe(48), secrets.token_urlsafe(48)
        template = (ROOT / "backend/.env.example").read_text()
        template = template.replace(
            "JWT_SECRET=replace-with-at-least-32-random-characters", f"JWT_SECRET={jwt_secret}"
        )
        template = template.replace(
            "DETECTOR_API_KEY=replace-with-at-least-32-random-characters",
            f"DETECTOR_API_KEY={detector_key}",
        )
        backend.write_text(template)
        backend.chmod(0o600)
        print("Created backend/.env with random secrets.")
    else:
        print("Preserved existing backend/.env.")
    if not detector.exists():
        values = dict(
            line.split("=", 1)
            for line in backend.read_text().splitlines()
            if "=" in line and not line.startswith("#")
        )
        template = (ROOT / "detector/.env.example").read_text()
        detector.write_text(
            template.replace(
                "replace-with-at-least-32-random-characters", values["DETECTOR_API_KEY"]
            )
        )
        detector.chmod(0o600)
        print("Created detector/.env with the matching detector key.")
    else:
        print("Preserved existing detector/.env.")


if __name__ == "__main__":
    main()
