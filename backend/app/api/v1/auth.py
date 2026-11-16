"""Sign-up, sign-in and sign-out (ADR 0009). The session lives in an HttpOnly cookie."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.concurrency import run_in_threadpool

from app.api.deps import get_auth, get_current_user
from app.schemas.auth import AuthPolicy, SessionCreate, SessionRead, UserCreate, UserRead
from app.services.auth import SESSION_COOKIE, AuthService

router = APIRouter(prefix="/auth", tags=["auth"])
Auth = Annotated[AuthService, Depends(get_auth)]
User = Annotated[UserRead, Depends(get_current_user)]


def _start_session(auth: AuthService, user: UserRead, response: Response) -> SessionRead:
    response.set_cookie(
        SESSION_COOKIE,
        auth.open_session(user),
        max_age=int(auth.session_ttl.total_seconds()),
        httponly=True,
        secure=auth.is_cookie_secure,
        # never sent on cross-site requests, which is the CSRF protection of this API
        samesite="strict",
        path="/",
    )
    return SessionRead(user=user, consent_pending=auth.has_pending_consent(user))


@router.get("/policy")
async def get_policy(auth: Auth) -> AuthPolicy:
    """Whether sign-up is open and needs the department code."""
    return auth.get_policy()


# hashing a password blocks for a moment, so it runs in the thread pool
@router.post("/users", status_code=status.HTTP_201_CREATED)
async def create_user(body: UserCreate, auth: Auth, response: Response) -> SessionRead:
    """Create an account and sign it in; the consent decision follows on its own screen."""
    return _start_session(auth, await run_in_threadpool(auth.sign_up, body), response)


@router.post("/session")
async def create_session(body: SessionCreate, auth: Auth, response: Response) -> SessionRead:
    """Sign in (401 INVALID_CREDENTIALS, 429 LOGIN_THROTTLED)."""
    return _start_session(auth, await run_in_threadpool(auth.sign_in, body), response)


@router.get("/session")
async def get_session(user: User, auth: Auth) -> SessionRead:
    """Who is signed in (401 NOT_AUTHENTICATED otherwise)."""
    return SessionRead(user=user, consent_pending=auth.has_pending_consent(user))


@router.delete("/session", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(request: Request, auth: Auth, response: Response) -> None:
    """Sign out."""
    auth.close_session(request.cookies.get(SESSION_COOKIE))
    response.delete_cookie(SESSION_COOKIE, path="/")
