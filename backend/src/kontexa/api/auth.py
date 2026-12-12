"""Authentication and session lifecycle API router."""

import secrets
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response, status

from kontexa.api.deps import (
    get_auth_service,
    get_current_user_and_session,
    get_oauth_login_service,
    get_settings,
    require_csrf,
)
from kontexa.core.config import Settings
from kontexa.database.models.sessions import UserSession
from kontexa.database.models.users import User
from kontexa.schemas.auth import (
    AuthSessionResponse,
    CurrentUserResponse,
    LoginRequest,
    RegisterRequest,
    UserProfileResponse,
)
from kontexa.services.auth import AuthService
from kontexa.services.oauth_login import (
    OAUTH_TX_TTL_SECONDS,
    OAuthLoginService,
    generate_pkce_pair,
    read_oauth_transaction,
    sign_oauth_transaction,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])

OAUTH_TX_COOKIE = "kontexa_oauth_tx"


def _oauth_cookie_path(settings: Settings) -> str:
    return f"{settings.api_v1_prefix}/auth"


def _set_oauth_tx_cookie(response: Response, data: dict[str, str], settings: Settings) -> None:
    """Keep OAuth state, nonce and PKCE verifier server-signed in an HttpOnly cookie."""
    response.set_cookie(
        key=OAUTH_TX_COOKIE,
        value=sign_oauth_transaction(data, settings.csrf_secret),
        max_age=OAUTH_TX_TTL_SECONDS,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,
        path=_oauth_cookie_path(settings),
    )


def _pop_oauth_tx(
    request: Request, response: Response, provider: str, settings: Settings
) -> dict[str, Any]:
    """Read and clear the OAuth transaction cookie so it can only be used once."""
    response.delete_cookie(
        key=OAUTH_TX_COOKIE,
        path=_oauth_cookie_path(settings),
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,
    )
    return read_oauth_transaction(
        request.cookies.get(OAUTH_TX_COOKIE), settings.csrf_secret, provider
    )


def _set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    """Set the HttpOnly, Secure, SameSite session cookie on the response."""
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        max_age=settings.session_max_age_seconds,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,
        path="/",
    )


def _clear_session_cookie(response: Response, settings: Settings) -> None:
    """Clear the session cookie from the client browser."""
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,
    )


@router.post(
    "/register",
    response_model=UserProfileResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
    description="Creates a new account with securely hashed credentials.",
)
async def register(
    payload: RegisterRequest,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> UserProfileResponse:
    """Register a new user account."""
    user = await auth_service.register_user(payload)
    return UserProfileResponse(
        id=user.id,
        email=user.email,
        name=user.name,
        avatar_url=user.avatar_url,
        is_active=user.is_active,
        created_at=user.created_at,
    )


@router.post(
    "/login",
    response_model=AuthSessionResponse,
    summary="User authentication login",
    description="Authenticates credentials and establishes HttpOnly cookie with anti-CSRF token.",
)
async def login(
    request: Request,
    response: Response,
    payload: LoginRequest,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthSessionResponse:
    """Authenticate with email and password and establish a browser session."""
    user = await auth_service.authenticate_user(payload)

    # Extract client IP and user agent
    user_agent = request.headers.get("user-agent")
    ip_address = request.client.host if request.client else None

    raw_token, csrf_token, _ = await auth_service.create_session(
        user_id=user.id,
        user_agent=user_agent,
        ip_address=ip_address,
    )

    _set_session_cookie(response, raw_token, settings)

    # Attach CSRF token header for convenient client inspection
    response.headers["x-csrf-token"] = csrf_token

    context = await auth_service.get_current_user_context(user.id)
    active_workspace_id = context.workspaces[0].workspace_id if context.workspaces else None

    return AuthSessionResponse(
        user=UserProfileResponse(
            id=user.id,
            email=user.email,
            name=user.name,
            avatar_url=user.avatar_url,
            is_active=user.is_active,
            created_at=user.created_at,
        ),
        active_workspace_id=active_workspace_id,
        csrf_token=csrf_token,
    )


@router.post(
    "/logout",
    status_code=status.HTTP_200_OK,
    summary="Sign out and revoke active session",
    description="Revokes the server-side session and clears the browser session cookie.",
    dependencies=[Depends(require_csrf)],
)
async def logout(
    request: Request,
    response: Response,
    auth_ctx: Annotated[tuple[User, UserSession, str], Depends(get_current_user_and_session)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, str]:
    """Revoke the current session and instruct the browser to delete the cookie."""
    session_token = request.cookies.get(settings.session_cookie_name)
    if session_token:
        await auth_service.revoke_session(session_token)

    _clear_session_cookie(response, settings)
    return {"status": "ok", "message": "Successfully signed out."}


@router.get(
    "/me",
    response_model=CurrentUserResponse,
    summary="Get current user context",
    description="Returns the profile and workspace memberships of the authenticated user.",
)
async def get_current_user_info(
    auth_ctx: Annotated[tuple[User, UserSession, str], Depends(get_current_user_and_session)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> CurrentUserResponse:
    """Return the active user profile and their associated workspace memberships."""
    user, _, _ = auth_ctx
    return await auth_service.get_current_user_context(user.id)


@router.get(
    "/csrf",
    summary="Get CSRF token for current session",
    description="Returns the active session CSRF token for state-mutating requests.",
)
async def get_csrf(
    auth_ctx: Annotated[tuple[User, UserSession, str], Depends(get_current_user_and_session)],
) -> dict[str, str]:
    """Return the active session's double-submit CSRF token."""
    _, _, csrf_token = auth_ctx
    return {"csrf_token": csrf_token}


@router.get(
    "/google/init",
    summary="Initialize Google OIDC login",
    description="Generates state, nonce, PKCE challenge, and Google authorization URL.",
)
async def google_oauth_init(
    response: Response,
    oauth_service: Annotated[OAuthLoginService, Depends(get_oauth_login_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, str]:
    """Initialize Google OIDC authorization code + PKCE flow."""
    state = secrets.token_urlsafe(24)
    nonce = secrets.token_urlsafe(24)
    verifier, challenge = generate_pkce_pair()
    url = oauth_service.get_google_auth_url(state=state, nonce=nonce, code_challenge=challenge)
    _set_oauth_tx_cookie(
        response,
        {"provider": "google", "state": state, "nonce": nonce, "code_verifier": verifier},
        settings,
    )
    return {"authorization_url": url}


@router.post(
    "/google/callback",
    response_model=AuthSessionResponse,
    summary="Complete Google OIDC login",
)
async def google_oauth_callback(
    request: Request,
    response: Response,
    code: Annotated[str, Query()],
    state: Annotated[str, Query()],
    oauth_service: Annotated[OAuthLoginService, Depends(get_oauth_login_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthSessionResponse:
    """Validate Google OIDC callback and establish HttpOnly session."""
    transaction = _pop_oauth_tx(request, response, "google", settings)
    user, session_token, csrf_token = await oauth_service.handle_google_callback(
        code=code,
        state=state,
        transaction=transaction,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    _set_session_cookie(response, session_token, settings)
    return AuthSessionResponse(
        user=UserProfileResponse(
            id=user.id,
            email=user.email,
            name=user.name,
            avatar_url=user.avatar_url,
            is_active=user.is_active,
            created_at=user.created_at,
        ),
        csrf_token=csrf_token,
    )


@router.get(
    "/github/init",
    summary="Initialize GitHub OAuth login",
    description="Generates state and GitHub authorization URL for user authentication.",
)
async def github_oauth_init(
    response: Response,
    oauth_service: Annotated[OAuthLoginService, Depends(get_oauth_login_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, str]:
    """Initialize GitHub OAuth App user login flow."""
    state = secrets.token_urlsafe(24)
    url = oauth_service.get_github_auth_url(state=state)
    _set_oauth_tx_cookie(response, {"provider": "github", "state": state}, settings)
    return {"authorization_url": url}


@router.post(
    "/github/callback",
    response_model=AuthSessionResponse,
    summary="Complete GitHub OAuth login",
)
async def github_oauth_callback(
    request: Request,
    response: Response,
    code: Annotated[str, Query()],
    state: Annotated[str, Query()],
    oauth_service: Annotated[OAuthLoginService, Depends(get_oauth_login_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthSessionResponse:
    """Validate GitHub OAuth callback and establish HttpOnly session."""
    transaction = _pop_oauth_tx(request, response, "github", settings)
    user, session_token, csrf_token = await oauth_service.handle_github_callback(
        code=code,
        state=state,
        transaction=transaction,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    _set_session_cookie(response, session_token, settings)
    return AuthSessionResponse(
        user=UserProfileResponse(
            id=user.id,
            email=user.email,
            name=user.name,
            avatar_url=user.avatar_url,
            is_active=user.is_active,
            created_at=user.created_at,
        ),
        csrf_token=csrf_token,
    )
