from app.auth.security import DUMMY_HASH, current_user, issue_token, password_hash
from app.database import database
from app.schemas.requests import Login
from app.services.rate_limit import client_ip
from app.utils.documents import public
from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login")
async def login(body: Login, request: Request, db=Depends(database)):
    state = request.app.state
    ip = client_ip(request, state.config.trusted_proxy_ips)
    email = str(body.email).strip().lower()

    ip_ok, ip_retry = state.login_ip_limiter.check(ip)
    acct_ok, acct_retry = state.login_account_limiter.check(email)
    if not ip_ok or not acct_ok:
        retry_after = max(ip_retry, acct_retry)
        raise HTTPException(
            429,
            "Too many login attempts; retry later",
            headers={"Retry-After": str(retry_after)},
        )

    user = await db.users.find_one({"email": email})
    valid = await run_in_threadpool(
        password_hash.verify, body.password, user["password_hash"] if user else DUMMY_HASH
    )
    if not valid or not user or user.get("role") != "admin":
        state.login_ip_limiter.record(ip)
        state.login_account_limiter.record(email)
        raise HTTPException(401, "Invalid email or password")

    state.login_account_limiter.reset(email)
    return {
        "access_token": issue_token(str(user["_id"]), state.config),
        "token_type": "bearer",
    }


@router.get("/me")
async def me(user=Depends(current_user)):
    return public(user)
