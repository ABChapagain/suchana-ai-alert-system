"""ASGI middleware enforcing detector auth and upload size bounds before body parsing."""

import json
import secrets


class _PayloadTooLarge(Exception):
    pass


async def _send_json(send, status_code: int, message: str):
    body = json.dumps({"error": {"code": status_code, "message": message}}).encode()
    await send(
        {
            "type": "http.response.start",
            "status": status_code,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


class UploadGuardMiddleware:
    """Rejects unauthorized or oversized detector uploads before multipart buffering."""

    def __init__(self, app, app_ref):
        self.app = app
        self.app_ref = app_ref

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("method") != "POST":
            return await self.app(scope, receive, send)

        path = scope.get("path", "")
        if path == "/api/v1/detector/detections":
            config = self.app_ref.state.config
            limit = config.max_upload_bytes + config.multipart_overhead_bytes
        elif path == "/api/v1/detector/preview":
            config = self.app_ref.state.config
            limit = 512000
        else:
            return await self.app(scope, receive, send)

        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        provided_key = headers.get(b"x-detector-key", b"").decode("latin1")
        expected_key = config.detector_api_key.get_secret_value()
        if not provided_key or not secrets.compare_digest(provided_key, expected_key):
            await _send_json(send, 401, "Invalid detector API key")
            return

        if b"content-length" in headers:
            try:
                content_length = int(headers[b"content-length"].decode("latin1"))
            except ValueError:
                await _send_json(send, 400, "Invalid Content-Length header")
                return
            if content_length < 0:
                await _send_json(send, 400, "Invalid Content-Length header")
                return
            if content_length > limit:
                await _send_json(send, 413, "Request body exceeds upload limit")
                return

        received = 0

        async def guarded_receive():
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise _PayloadTooLarge()
            return message

        try:
            await self.app(scope, guarded_receive, send)
        except _PayloadTooLarge:
            await _send_json(send, 413, "Request body exceeds upload limit")
