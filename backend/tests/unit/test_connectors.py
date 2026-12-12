"""Unit & security tests for Sprint 15 — Connectors, AES-GCM token encryption, and OAuth."""

import hashlib
import hmac
import uuid
from datetime import UTC, datetime

import pytest

from kontexa.connectors.base import (
    ConnectorCapability,
    ConnectorType,
)
from kontexa.connectors.crypto import decrypt_token, encrypt_token
from kontexa.connectors.github import GitHubConnector
from kontexa.core.config import Settings
from kontexa.core.exceptions import ValidationError
from kontexa.database.models.audit import AuditLog
from kontexa.database.models.integrations import Integration
from kontexa.database.models.projects import Project
from kontexa.database.models.repositories import Repository
from kontexa.database.models.workspaces import Workspace
from kontexa.schemas.connectors import (
    LinkRepositoriesRequest,
    OAuthCallbackRequest,
)
from kontexa.services.connectors import ConnectorService
from kontexa.services.workspaces import WorkspaceRole, WorkspaceService

# ---------------------------------------------------------------------------
# AES-256-GCM Token Encryption Unit Tests
# ---------------------------------------------------------------------------


def test_token_encryption_roundtrip() -> None:
    """Verify AES-256-GCM encryption roundtrips correctly to original plaintext."""
    token = "gho_16C7e42F292c6912E7710c838347Ae178B4a"
    key = "test-master-encryption-key-for-oauth-32b"

    ciphertext = encrypt_token(token, key_material=key)
    assert ciphertext != token
    assert len(ciphertext) > len(token)

    decrypted = decrypt_token(ciphertext, key_material=key)
    assert decrypted == token


def test_token_decryption_tamper_detection() -> None:
    """Tampering with ciphertext or authentication tag must cause decryption failure."""
    token = "sensitive_oauth_secret"
    key = "test-master-encryption-key-for-oauth-32b"
    ciphertext = encrypt_token(token, key_material=key)

    # Flip a byte in the base64 payload
    tampered = ciphertext[:-4] + "AAAA"
    with pytest.raises(ValueError) as exc:
        decrypt_token(tampered, key_material=key)
    assert "Failed to decrypt connector token" in str(exc.value)


# ---------------------------------------------------------------------------
# GitHub Connector Unit & Webhook Signature Tests
# ---------------------------------------------------------------------------


def test_github_connector_capabilities_and_scopes() -> None:
    """Verify GitHub connector declares minimal scopes and appropriate capabilities."""
    settings = Settings(
        database_url="postgresql+asyncpg://user:pass@localhost:5432/kontexa",
        github_client_id="mock_id",
        github_client_secret="mock_secret",
    )
    connector = GitHubConnector(settings=settings)

    assert connector.provider_type == ConnectorType.GITHUB
    assert ConnectorCapability.READ_REPOSITORIES in connector.capabilities
    assert ConnectorCapability.WEBHOOKS in connector.capabilities

    auth_info = connector.get_authorization_url(state="test_state_123")
    assert "github.com/login/oauth/authorize" in auth_info.authorization_url
    assert "client_id=mock_id" in auth_info.authorization_url
    assert "state=test_state_123" in auth_info.authorization_url
    assert "repo" in auth_info.scopes


def test_github_webhook_hmac_signature_validation() -> None:
    """Verify HMAC SHA-256 signature verification blocks unauthorized payloads."""
    connector = GitHubConnector()
    secret = "webhook_secret_key_123"
    payload = b'{"action":"push","ref":"refs/heads/main"}'

    # Compute valid signature
    digest = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    valid_header = f"sha256={digest}"

    assert connector.validate_webhook_signature(payload, valid_header, secret) is True
    # Invalid secret fails
    assert connector.validate_webhook_signature(payload, valid_header, "wrong_secret") is False
    # Tampered payload fails
    assert connector.validate_webhook_signature(b"tampered", valid_header, secret) is False
    # Missing header fails
    assert connector.validate_webhook_signature(payload, None, secret) is False

    # Regression: with no secret configured, an empty-key HMAC used to be accepted.
    empty_key_sig = "sha256=" + hmac.new(b"", payload, hashlib.sha256).hexdigest()
    assert connector.validate_webhook_signature(payload, empty_key_sig, "") is False


# ---------------------------------------------------------------------------
# Connector Domain Service & In-Memory Database Tests
# ---------------------------------------------------------------------------


class MockConnectorSession:
    """In-memory session mock for connector, integration, and repository operations."""

    def __init__(self) -> None:
        self.workspaces: dict[uuid.UUID, Workspace] = {}
        self.projects: dict[uuid.UUID, Project] = {}
        self.integrations: dict[uuid.UUID, Integration] = {}
        self.repositories: dict[uuid.UUID, Repository] = {}
        self.audit_logs: list[AuditLog] = []

    def add(self, instance: object) -> None:
        now = datetime.now(UTC)
        if isinstance(instance, Workspace):
            if not getattr(instance, "id", None):
                instance.id = uuid.uuid4()
            instance.deleted_at = None
            self.workspaces[instance.id] = instance
        elif isinstance(instance, Project):
            if not getattr(instance, "id", None):
                instance.id = uuid.uuid4()
            instance.deleted_at = None
            self.projects[instance.id] = instance
        elif isinstance(instance, Integration):
            if not getattr(instance, "id", None):
                instance.id = uuid.uuid4()
            instance.created_at = getattr(instance, "created_at", None) or now
            instance.deleted_at = None
            self.integrations[instance.id] = instance
        elif isinstance(instance, Repository):
            if not getattr(instance, "id", None):
                instance.id = uuid.uuid4()
            instance.created_at = getattr(instance, "created_at", None) or now
            instance.deleted_at = None
            self.repositories[instance.id] = instance
        elif isinstance(instance, AuditLog):
            self.audit_logs.append(instance)

    async def flush(self) -> None:
        pass

    async def commit(self) -> None:
        pass

    async def execute(self, stmt: object) -> object:
        compiled = stmt.compile()  # type: ignore[attr-defined]
        stmt_str = str(compiled)
        params = compiled.params

        class Result:
            def __init__(self, data: list[object]) -> None:
                self._data = data

            def scalars(self) -> object:
                return self

            def all(self) -> list[object]:
                return self._data

            def scalar_one_or_none(self) -> object | None:
                return self._data[0] if self._data else None

            def scalar_one(self) -> object:
                return self._data[0]

        if "FROM workspaces" in stmt_str:
            ws_id = params.get("id_1") or params.get("id")
            for ws in self.workspaces.values():
                if str(ws.id) == str(ws_id):
                    return Result([ws])
            return Result([])

        if "FROM projects" in stmt_str:
            p_id = params.get("id_1") or params.get("id")
            ws_id = params.get("workspace_id_1") or params.get("workspace_id")
            for p in self.projects.values():
                if str(p.id) == str(p_id):
                    if ws_id and str(p.workspace_id) != str(ws_id):
                        return Result([])
                    return Result([p])
            return Result([])

        if "FROM workspace_members" in stmt_str:
            return Result([WorkspaceRole.ADMIN])

        if "FROM integrations" in stmt_str:
            matched = []
            for i in self.integrations.values():
                if i.deleted_at is not None:
                    continue
                if stmt_str.startswith("SELECT integrations.id \nFROM"):
                    matched.append(i.id)
                else:
                    matched.append(i)
            return Result(matched)

        if "FROM repositories" in stmt_str:
            matched = []
            for r in self.repositories.values():
                if r.deleted_at is not None:
                    continue
                matched.append(r)
            return Result(matched)

        return Result([])


@pytest.mark.asyncio
async def test_connector_service_oauth_and_disconnect_lifecycle() -> None:
    """Verify OAuth code exchange encrypts tokens, emits audit logs, and disconnects cleanly."""
    session = MockConnectorSession()
    ws_id = uuid.uuid4()
    user_id = uuid.uuid4()
    project_id = uuid.uuid4()

    session.add(Workspace(id=ws_id, name="Eng WS"))
    session.add(Project(id=project_id, workspace_id=ws_id, name="Core Project"))

    ws_service = WorkspaceService(db=session)  # type: ignore[arg-type]
    service = ConnectorService(db=session, ws_service=ws_service)  # type: ignore[arg-type]

    # 1. Initiate OAuth
    init_res = await service.initiate_oauth(
        workspace_id=ws_id, user_id=user_id, provider=ConnectorType.GITHUB
    )
    assert "github.com" in init_res.authorization_url
    assert str(ws_id) not in init_res.state  # opaque signed value, not raw ids

    # 2. Complete OAuth code exchange
    callback_payload = OAuthCallbackRequest(
        code="mock_auth_code_xyz",
        state=init_res.state,
    )
    integration = await service.handle_oauth_callback(
        workspace_id=ws_id,
        user_id=user_id,
        provider=ConnectorType.GITHUB,
        payload=callback_payload,
    )

    assert integration.enabled is True
    assert integration.config is not None
    # Token must be encrypted at rest, NOT stored in plain text
    assert "gho_mock_access_token" not in integration.config["encrypted_token"]
    assert "encrypted_token" in integration.config

    # Audit log check
    assert len(session.audit_logs) >= 1
    assert session.audit_logs[0].action == "connector.github.connected"

    # 3. Disconnect integration
    await service.disconnect(workspace_id=ws_id, user_id=user_id, provider=ConnectorType.GITHUB)
    assert integration.enabled is False
    assert integration.deleted_at is not None
    assert any(log.action == "connector.github.disconnected" for log in session.audit_logs)


@pytest.mark.asyncio
async def test_connector_service_repository_linking() -> None:
    """Verify discovered repositories can be selected and linked to a project."""
    session = MockConnectorSession()
    ws_id = uuid.uuid4()
    user_id = uuid.uuid4()
    project_id = uuid.uuid4()

    session.add(Workspace(id=ws_id, name="Eng WS"))
    session.add(Project(id=project_id, workspace_id=ws_id, name="Core Project"))

    ws_service = WorkspaceService(db=session)  # type: ignore[arg-type]
    service = ConnectorService(db=session, ws_service=ws_service)  # type: ignore[arg-type]

    # Connect GitHub integration with encrypted mock token
    integration = Integration(
        workspace_id=ws_id,
        type="github",
        config={
            "encrypted_token": encrypt_token("gho_mock_access_token_123"),
            "scopes": ["repo"],
        },
        enabled=True,
    )
    session.add(integration)

    # List remote repos
    discovered = await service.list_remote_repositories(workspace_id=ws_id, user_id=user_id)
    assert len(discovered) >= 1
    assert discovered[0].name == "kontexa-core"

    # Link repo to project
    link_req = LinkRepositoriesRequest(
        project_id=project_id,
        repositories=[discovered[0]],
    )
    connected = await service.link_repositories(
        workspace_id=ws_id,
        user_id=user_id,
        request=link_req,
    )

    assert len(connected) == 1
    assert connected[0].full_name == "kontexa/kontexa-core"
    assert connected[0].project_id == project_id
    assert len(session.repositories) == 1


async def test_connector_oauth_rejects_forged_or_foreign_state() -> None:
    """Regression: state was 'ws:user:nonce' and the nonce was never checked."""
    session = MockConnectorSession()
    ws_id, other_ws, user_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    session.add(Workspace(id=ws_id, name="Eng WS"))
    session.add(Workspace(id=other_ws, name="Other WS"))
    ws_service = WorkspaceService(db=session)  # type: ignore[arg-type]
    service = ConnectorService(db=session, ws_service=ws_service)  # type: ignore[arg-type]

    init_res = await service.initiate_oauth(
        workspace_id=ws_id, user_id=user_id, provider=ConnectorType.GITHUB
    )
    forged = f"{ws_id}:{user_id}:anything"
    cases = [
        (ws_id, user_id, ConnectorType.GITHUB, forged),
        (other_ws, user_id, ConnectorType.GITHUB, init_res.state),
        (ws_id, uuid.uuid4(), ConnectorType.GITHUB, init_res.state),
        (ws_id, user_id, ConnectorType.LINEAR, init_res.state),
    ]
    for target_ws, target_user, provider, state in cases:
        with pytest.raises(ValidationError, match="OAuth state"):
            await service.handle_oauth_callback(
                workspace_id=target_ws,
                user_id=target_user,
                provider=provider,
                payload=OAuthCallbackRequest(code="c", state=state),
            )


def test_github_push_webhook_route_queues_sync() -> None:
    """Signed push events reach the sync service; unsigned or malformed ones are refused."""
    import json
    from unittest.mock import AsyncMock, MagicMock, patch

    from fastapi.testclient import TestClient

    from kontexa.api.deps import get_repository_sync_service
    from kontexa.main import create_app

    secret = "whsec"
    sync = MagicMock()
    sync.enqueue_for_push = AsyncMock(return_value=1)
    app = create_app(Settings(_env_file=None, app_env="test"))  # type: ignore[call-arg]
    app.dependency_overrides[get_repository_sync_service] = lambda: sync
    client = TestClient(app)

    def post(body: bytes, sig_secret: str | None) -> object:
        headers = {"X-GitHub-Event": "push"}
        if sig_secret is not None:
            digest = hmac.new(sig_secret.encode(), body, hashlib.sha256).hexdigest()
            headers["X-Hub-Signature-256"] = f"sha256={digest}"
        return client.post("/api/v1/webhooks/github", content=body, headers=headers)

    event = json.dumps({"ref": "refs/heads/main", "repository": {"full_name": "o/r"}}).encode()
    with patch("kontexa.api.connectors.default_settings") as settings:
        settings.github_webhook_secret = secret
        assert post(event, None).status_code == 401  # type: ignore[attr-defined]
        assert post(event, "wrong").status_code == 401  # type: ignore[attr-defined]
        assert post(b"not json", secret).status_code == 400  # type: ignore[attr-defined]
        ok = post(event, secret)
        assert ok.status_code == 200  # type: ignore[attr-defined]
        assert ok.json() == {"status": "accepted", "queued": 1}  # type: ignore[attr-defined]
    sync.enqueue_for_push.assert_awaited_once_with("o/r", "refs/heads/main")
