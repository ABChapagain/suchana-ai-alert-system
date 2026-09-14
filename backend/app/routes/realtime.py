import asyncio
import time

from app.auth.security import decode_token, user_from_token
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pymongo.errors import PyMongoError

router = APIRouter()


@router.websocket("/ws/alerts")
async def alerts_socket(socket: WebSocket):
    await socket.accept()
    manager = socket.app.state.manager
    try:
        auth = await asyncio.wait_for(socket.receive_json(), timeout=10)
        if not isinstance(auth, dict) or auth.get("type") != "authenticate":
            raise HTTPException(401, "Authentication required")
        token = auth.get("token", "")
        claims = decode_token(token, socket.app.state.config)
        await user_from_token(token, socket.app)
        manager.add(socket, claims["exp"])
        await socket.send_json({"type": "connected"})
        while True:
            remaining = claims["exp"] - time.time()
            if remaining <= 0:
                await socket.close(code=4401)
                break
            try:
                message = await asyncio.wait_for(socket.receive_json(), timeout=min(30, remaining))
                if isinstance(message, dict) and message.get("type") == "ping":
                    await socket.send_json({"type": "pong"})
            except TimeoutError:
                if time.time() >= claims["exp"]:
                    await socket.close(code=4401)
                    break
    except WebSocketDisconnect:
        pass
    except (HTTPException, TimeoutError, ValueError, TypeError):
        await socket.close(code=4401)
    except PyMongoError:
        await socket.close(code=1013)
    finally:
        manager.remove(socket)
