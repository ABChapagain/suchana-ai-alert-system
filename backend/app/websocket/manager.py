import asyncio
import logging

from fastapi import WebSocket
from fastapi.encoders import jsonable_encoder

logger = logging.getLogger(__name__)


class ConnectionManager:
    def __init__(self):
        self.clients: dict[WebSocket, float] = {}

    def add(self, socket: WebSocket, expires_at: float):
        self.clients[socket] = expires_at
        logger.info("websocket_connected clients=%s", len(self.clients))

    def remove(self, socket: WebSocket):
        self.clients.pop(socket, None)
        logger.info("websocket_disconnected clients=%s", len(self.clients))

    async def broadcast(self, message: dict):
        async def send(socket, expiry):
            import time

            try:
                if time.time() >= expiry:
                    await socket.close(code=4401)
                    self.remove(socket)
                    return
                await asyncio.wait_for(socket.send_json(jsonable_encoder(message)), timeout=3)
            except Exception:
                self.remove(socket)

        await asyncio.gather(
            *(send(socket, expiry) for socket, expiry in list(self.clients.items()))
        )
