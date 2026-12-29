import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pymongo.errors import DuplicateKeyError, PyMongoError
from starlette.exceptions import HTTPException

from app.config import Settings
from app.database import connect
from app.routes import alerts, auth, camera, detections, push, realtime, system
from app.services.camera_policy import resolve_camera_policy
from app.services.notifications import NotificationWorker
from app.services.rate_limit import SlidingWindowLimiter
from app.services.upload_guard import UploadGuardMiddleware
from app.websocket.manager import ConnectionManager

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger(__name__)


def create_app(config: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app):
        cfg = config or Settings()
        app.state.config = cfg
        app.state.config.upload_dir.mkdir(parents=True, exist_ok=True)
        app.state.preview_until = 0
        app.state.preview = None
        app.state.event_lock = asyncio.Lock()
        app.state.subscription_lock = asyncio.Lock()
        app.state.login_ip_limiter = SlidingWindowLimiter(
            cfg.login_rate_limit_attempts, cfg.login_rate_limit_window_seconds
        )
        app.state.login_account_limiter = SlidingWindowLimiter(
            cfg.login_rate_limit_attempts, cfg.login_rate_limit_window_seconds
        )
        app.state.write_limiter = SlidingWindowLimiter(
            cfg.write_rate_limit_attempts, cfg.write_rate_limit_window_seconds
        )
        app.state.detection_limiter = SlidingWindowLimiter(
            cfg.detection_rate_limit_attempts, cfg.detection_rate_limit_window_seconds
        )
        app.state.manager = ConnectionManager()
        try:
            app.state.client, app.state.db = await connect(app.state.config)
            policy = await resolve_camera_policy(app.state.db, app_state=app.state)
            app.state.camera_enabled = policy["camera_enabled"]
            app.state.notification_worker = NotificationWorker(app.state)
            app.state.notification_worker.start()
        except PyMongoError:
            logger.error("database_unavailable Check MongoDB service and MONGODB_URI")
            raise RuntimeError("MongoDB unavailable; check service and MONGODB_URI") from None
        logger.info("backend_started")
        try:
            yield
        finally:
            await app.state.notification_worker.stop()
            await app.state.client.close()

    app = FastAPI(title="Suchana API", version="1.0.0", lifespan=lifespan)
    if config is not None and config.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=config.cors_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=["Authorization", "Content-Type"],
        )
    app.add_middleware(UploadGuardMiddleware, app_ref=app)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.status_code, "message": str(exc.detail)}},
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        # Never echo submitted passwords, API keys or arbitrary input in error responses.
        details = [
            {"field": ".".join(str(part) for part in error["loc"]), "message": error["msg"]}
            for error in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content={
                "error": {"code": 422, "message": "Request validation failed", "details": details}
            },
        )

    @app.exception_handler(PyMongoError)
    async def database_error(request: Request, exc: PyMongoError):
        code = 409 if isinstance(exc, DuplicateKeyError) else 503
        logger.error("database_operation_failed type=%s", type(exc).__name__)
        return JSONResponse(
            status_code=code,
            content={
                "error": {
                    "code": code,
                    "message": "Record already exists"
                    if code == 409
                    else "Database unavailable; retry shortly",
                }
            },
        )

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception):
        logger.error("request_failed type=%s", type(exc).__name__)
        return JSONResponse(
            status_code=500, content={"error": {"code": 500, "message": "Unexpected server error"}}
        )

    @app.get("/health", tags=["Health"])
    async def health(request: Request):
        await request.app.state.db.command("ping")
        return {"status": "ok", "database": "connected"}

    for router in (
        push.router,
        camera.router,
        auth.router,
        detections.router,
        alerts.router,
        system.router,
    ):
        app.include_router(router, prefix="/api/v1")
    app.include_router(realtime.router)
    app.mount(
        "/",
        StaticFiles(directory=Path(__file__).resolve().parents[2] / "web", html=True),
        name="web",
    )
    return app


app = create_app()
