"""Unit test suite for AI Gateway REST API endpoints (/api/v1/ai)."""

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from kontexa.ai.gateway import AIGateway
from kontexa.ai.providers.mock import MockAIProvider
from kontexa.api.deps import get_ai_gateway, get_current_user, require_csrf
from kontexa.core.config import Settings
from kontexa.database.models.users import User
from kontexa.main import create_app


@pytest.fixture
def test_app():
    """Create test FastAPI instance with mock AI Gateway."""
    settings = Settings(
        database_url="postgresql+asyncpg://user:pass@localhost/db",
        ai_default_provider="mock",
    )
    app = create_app(settings_override=settings)

    mock_provider = MockAIProvider()
    gateway = AIGateway(settings=settings, custom_providers={"mock": mock_provider})
    app.dependency_overrides[get_ai_gateway] = lambda: gateway

    fake_user = User(
        id=uuid.uuid4(),
        email="developer@kontexa.dev",
        name="Test Dev",
    )
    app.dependency_overrides[get_current_user] = lambda: fake_user
    # Authentication is faked above; CSRF is covered by test_csrf_coverage and test_auth.
    app.dependency_overrides[require_csrf] = lambda: None

    return app


@pytest.mark.asyncio
async def test_get_ai_models_endpoint(test_app) -> None:
    """GET /api/v1/ai/models returns list of configured foundational models."""
    async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as client:
        response = await client.get("/api/v1/ai/models")

    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) >= 5

    names = [m["model_name"] for m in data]
    assert "gpt-4o" in names
    assert "gpt-4o-mini" in names
    assert "text-embedding-3-small" in names
    assert "mock-chat" in names


@pytest.mark.asyncio
async def test_get_ai_models_filtering_by_capability(test_app) -> None:
    """GET /api/v1/ai/models?capability=chat filters properly."""
    async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as client:
        response = await client.get("/api/v1/ai/models?capability=chat")

    assert response.status_code == 200
    data = response.json()
    assert all(m["capability"] == "chat" for m in data)


@pytest.mark.asyncio
async def test_get_ai_health_endpoint(test_app) -> None:
    """GET /api/v1/ai/health verifies provider operational readiness."""
    async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as client:
        response = await client.get("/api/v1/ai/health?provider=mock")

    assert response.status_code == 200
    data = response.json()
    assert data["provider"] == "mock"
    assert data["is_healthy"] is True


@pytest.mark.asyncio
async def test_post_ai_completions_authenticated(test_app) -> None:
    """POST /api/v1/ai/completions executes completion and returns token metrics."""
    payload = {
        "messages": [{"role": "user", "content": "How do we write test cases?"}],
        "system_prompt": "Answer concisely",
        "temperature": 0.2,
    }

    async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as client:
        response = await client.post("/api/v1/ai/completions", json=payload)

    assert response.status_code == 200
    data = response.json()
    assert "content" in data
    assert data["provider"] == "mock"
    assert data["usage"]["total_tokens"] > 0
    assert data["finish_reason"] == "stop"


@pytest.mark.asyncio
async def test_post_ai_embeddings_authenticated(test_app) -> None:
    """POST /api/v1/ai/embeddings generates dense vector embeddings."""
    payload = {
        "texts": ["First document chunk", "Second codebase symbol"],
    }

    async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as client:
        response = await client.post("/api/v1/ai/embeddings", json=payload)

    assert response.status_code == 200
    data = response.json()
    assert len(data["embeddings"]) == 2
    assert data["dimensions"] == 1536
    assert data["provider"] == "mock"


@pytest.mark.asyncio
async def test_get_ai_prompt_templates(test_app) -> None:
    """GET /api/v1/ai/templates returns registered prompt templates."""
    async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as client:
        response = await client.get("/api/v1/ai/templates")

    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    names = [t["name"] for t in data]
    assert "system_chat" in names
    assert "code_explanation" in names


@pytest.mark.asyncio
async def test_render_prompt_template_endpoint(test_app) -> None:
    """POST /api/v1/ai/templates/{name}/render validates and interpolates prompt."""
    payload = {
        "variables": {
            "workspace_name": "Test Workspace",
            "project_name": "Core Service",
        }
    }

    async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as client:
        response = await client.post("/api/v1/ai/templates/system_chat/render", json=payload)

    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "system_chat"
    assert "Test Workspace" in data["rendered_prompt"]
    assert "Core Service" in data["rendered_prompt"]


@pytest.mark.asyncio
async def test_render_prompt_template_missing_variable_returns_422(test_app) -> None:
    """POST /api/v1/ai/templates/{name}/render with missing required variable returns 422."""
    payload = {"variables": {}}  # missing workspace_name

    async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as client:
        response = await client.post("/api/v1/ai/templates/system_chat/render", json=payload)

    assert response.status_code == 422
    data = response.json()
    assert "Missing required template variables" in data["detail"]


@pytest.mark.asyncio
async def test_completions_unauthenticated_rejected() -> None:
    """POST /api/v1/ai/completions without session cookie returns 401."""
    settings = Settings(
        database_url="postgresql+asyncpg://user:pass@localhost/db",
        ai_default_provider="mock",
    )
    raw_app = create_app(settings_override=settings)

    payload = {"messages": [{"role": "user", "content": "Unauthenticated test"}]}

    async with AsyncClient(transport=ASGITransport(app=raw_app), base_url="http://test") as client:
        response = await client.post("/api/v1/ai/completions", json=payload)

    assert response.status_code == 401
