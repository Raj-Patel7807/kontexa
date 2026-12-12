"""Every state-changing route that uses the session cookie must verify a CSRF token."""

from collections.abc import Iterator
from typing import Any

from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute

from kontexa.api.deps import get_current_user_and_session, require_csrf
from kontexa.core.config import Settings
from kontexa.main import create_app

MUTATING = {"POST", "PUT", "PATCH", "DELETE"}

# Routes that run before a session exists, or authenticate another way.
PUBLIC_MUTATIONS = {
    "/auth/register",
    "/auth/login",
    "/auth/google/callback",
    "/auth/github/callback",
    "/webhooks/github",  # HMAC signature instead of a session
    "/ai/templates/{name}/render",  # pure string rendering, no session or side effects
}


def _calls(dependant: Dependant) -> Iterator[Any]:
    yield dependant.call
    for sub in dependant.dependencies:
        yield from _calls(sub)


def _routes(routes: list[Any]) -> Iterator[APIRoute]:
    for route in routes:
        if isinstance(route, APIRoute):
            yield route
        elif hasattr(route, "original_router"):  # FastAPI wraps included routers
            yield from _routes(route.original_router.routes)


def test_every_session_mutation_requires_csrf() -> None:
    app = create_app(Settings(app_env="test"))
    mutations = [r for r in _routes(app.routes) if r.methods & MUTATING]
    assert len(mutations) > 40  # guards against the walk silently finding nothing

    missing = set()
    for route in mutations:
        calls = set(_calls(route.dependant))
        if route.path in PUBLIC_MUTATIONS:
            assert get_current_user_and_session not in calls, route.path
            continue
        if require_csrf not in calls:
            missing.add(f"{sorted(route.methods)} {route.path}")

    assert not missing, f"mutating routes without CSRF: {sorted(missing)}"
