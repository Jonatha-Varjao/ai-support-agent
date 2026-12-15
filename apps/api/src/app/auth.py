from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Response
from pydantic import BaseModel, EmailStr
from sqlalchemy import select

from .config import CurrentUserDependency, create_access_token, settings
from .db import DbSession
from .models import User


class LoginRequest(BaseModel):
    email: EmailStr


class UserOut(BaseModel):
    id: str
    email: str
    role: str


class LoginResponse(BaseModel):
    access_token: str
    user: UserOut


router = APIRouter()


@router.post("/login", response_model=LoginResponse)
async def login(
    request: LoginRequest,
    response: Response,
    session: DbSession,
):
    """Demo-only auth flow. In production, add password or OAuth verification."""
    email = request.email
    desired_role = "admin" if email == settings.admin_email else "user"
    result = await session.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    if user is None:
        user = User(email=email, role=desired_role)
        session.add(user)
    elif desired_role == "admin" and user.role != "admin":
        user.role = "admin"
    await session.commit()
    await session.refresh(user)

    token = create_access_token(email, user.role, str(user.id))
    response.set_cookie(
        key=settings.cookie_name,
        value=token,
        max_age=int(timedelta(hours=settings.jwt_ttl_hours).total_seconds()),
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )
    return LoginResponse(
        access_token=token,
        user=UserOut(id=str(user.id), email=user.email, role=user.role),
    )


@router.post("/logout")
async def logout(response: Response):
    response.delete_cookie(settings.cookie_name)
    return {"status": "ok"}


@router.get("/me", response_model=UserOut)
async def me(user: CurrentUserDependency):
    return UserOut(id=str(user.id), email=user.email, role=user.role)
