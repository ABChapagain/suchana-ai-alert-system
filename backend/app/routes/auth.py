from app.auth.security import DUMMY_HASH, current_user, issue_token, password_hash
from app.database import database
from app.schemas.requests import Login
from app.utils.documents import public
from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login")
async def login(body: Login, request: Request, db=Depends(database)):
    user = await db.users.find_one({"email": str(body.email).lower()})
    valid = await run_in_threadpool(
        password_hash.verify, body.password, user["password_hash"] if user else DUMMY_HASH
    )
    if not valid or not user or user.get("role") != "admin":
        raise HTTPException(401, "Invalid email or password")
    return {
        "access_token": issue_token(str(user["_id"]), request.app.state.config),
        "token_type": "bearer",
    }


@router.get("/me")
async def me(user=Depends(current_user)):
    return public(user)
