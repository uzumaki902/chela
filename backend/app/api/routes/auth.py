import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Cookie, Depends, HTTPException, Query, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import (
    create_session_token,
    decrypt_token,
    encrypt_token,
    verify_session_token,
)
from app.db.session import get_db
from app.models.user import OAuthToken, User

router = APIRouter()

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"

# For local dev; in multi-worker prod, store OAuth state in Redis/DB/signed cookie
_OAUTH_STATES: dict[str, datetime] = {}


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.ENV == "production",
        max_age=settings.SESSION_MAX_AGE_SECONDS,
        path="/",
    )


async def get_current_user(
    db: AsyncSession = Depends(get_db),
    session_cookie: Optional[str] = Cookie(default=None, alias=settings.SESSION_COOKIE_NAME),
) -> User:
    if not session_cookie:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")

    user_id = verify_session_token(session_cookie)
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired session")

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    return user


@router.get("/google/connect")
async def google_connect():
    state = secrets.token_urlsafe(24)
    _OAUTH_STATES[state] = datetime.now(timezone.utc) + timedelta(minutes=10)

    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(settings.GOOGLE_SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
    }
    return RedirectResponse(url=f"{GOOGLE_AUTH_URL}?{urlencode(params)}")


@router.get("/google/callback")
async def google_callback(
    code: Optional[str] = Query(default=None),
    state: Optional[str] = Query(default=None),
    error: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    if error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Google OAuth error: {error}")

    if not code or not state:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing code or state")

    expires_at_state = _OAUTH_STATES.pop(state, None)
    if not expires_at_state or expires_at_state < datetime.now(timezone.utc):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired OAuth state")

    async with httpx.AsyncClient(timeout=15.0) as client:
        token_resp = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "redirect_uri": settings.GOOGLE_REDIRECT_URI,
                "grant_type": "authorization_code",
            },
        )
        if token_resp.status_code != 200:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Failed to exchange Google code")
        token_data = token_resp.json()

        access_token: Optional[str] = token_data.get("access_token")
        if not access_token:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No access token returned")

        userinfo_resp = await client.get(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if userinfo_resp.status_code != 200:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Failed to fetch Google user profile")
        userinfo = userinfo_resp.json()

    email: Optional[str] = userinfo.get("email")
    google_sub: Optional[str] = userinfo.get("id")
    name: Optional[str] = userinfo.get("name")

    if not email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Google account email unavailable")

    # Upsert User
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    if not user:
        user = User(email=email, name=name, google_sub=google_sub)
        db.add(user)
        await db.flush()
    else:
        if name:
            user.name = name
        if google_sub and not user.google_sub:
            user.google_sub = google_sub

    # Upsert OAuthToken
    token_result = await db.execute(
        select(OAuthToken).where(OAuthToken.user_id == user.id, OAuthToken.provider == "google")
    )
    oauth_token = token_result.scalar_one_or_none()

    expires_in = token_data.get("expires_in")
    token_expires_at = (
        datetime.now(timezone.utc) + timedelta(seconds=int(expires_in))
        if expires_in is not None
        else None
    )
    scope_str = token_data.get("scope", "")
    scopes_list = scope_str.split() if scope_str else settings.GOOGLE_SCOPES
    new_refresh_token = token_data.get("refresh_token")

    if not oauth_token:
        oauth_token = OAuthToken(
            user_id=user.id,
            provider="google",
            encrypted_access_token=encrypt_token(access_token),
            encrypted_refresh_token=encrypt_token(new_refresh_token) if new_refresh_token else None,
            scopes=scopes_list,
            expires_at=token_expires_at,
        )
        db.add(oauth_token)
    else:
        oauth_token.encrypted_access_token = encrypt_token(access_token)
        if new_refresh_token:
            oauth_token.encrypted_refresh_token = encrypt_token(new_refresh_token)
        oauth_token.scopes = scopes_list
        oauth_token.expires_at = token_expires_at

    await db.commit()

    redirect = RedirectResponse(url=f"{settings.FRONTEND_URL}?connected=google", status_code=status.HTTP_302_FOUND)
    _set_session_cookie(redirect, create_session_token(user.id))
    return redirect


@router.get("/me")
async def get_me(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    token_result = await db.execute(
        select(OAuthToken).where(OAuthToken.user_id == current_user.id, OAuthToken.provider == "google")
    )
    oauth_token = token_result.scalar_one_or_none()
    has_calendar_scope = bool(
        oauth_token
        and oauth_token.scopes
        and any("calendar" in s for s in oauth_token.scopes)
    )

    return {
        "id": str(current_user.id),
        "email": current_user.email,
        "name": current_user.name,
        "google_connected": oauth_token is not None,
        "has_calendar_scope": has_calendar_scope,
    }


async def get_valid_google_access_token(db: AsyncSession, user_id: uuid.UUID) -> str:
    """Reusable helper for calendar_service.py: refreshes if expired/near expiry."""
    result = await db.execute(
        select(OAuthToken).where(OAuthToken.user_id == user_id, OAuthToken.provider == "google")
    )
    oauth_token = result.scalar_one_or_none()
    if not oauth_token:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Google account not connected")

    now = datetime.now(timezone.utc)
    is_expired = (
        oauth_token.expires_at is not None
        and oauth_token.expires_at <= now + timedelta(seconds=60)
    )

    if not is_expired:
        return decrypt_token(oauth_token.encrypted_access_token)

    if not oauth_token.encrypted_refresh_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google refresh token missing; reconnect Google account",
        )

    refresh_token = decrypt_token(oauth_token.encrypted_refresh_token)
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
        )
        if resp.status_code != 200:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Failed to refresh Google token")
        data = resp.json()

    new_access_token = data["access_token"]
    oauth_token.encrypted_access_token = encrypt_token(new_access_token)
    if data.get("expires_in") is not None:
        oauth_token.expires_at = now + timedelta(seconds=int(data["expires_in"]))
    if data.get("refresh_token"):
        oauth_token.encrypted_refresh_token = encrypt_token(data["refresh_token"])

    await db.commit()
    return new_access_token


@router.post("/logout")
async def logout(response: Response):
    response.delete_cookie(key=settings.SESSION_COOKIE_NAME, path="/")
    return {"status": "logged_out"}