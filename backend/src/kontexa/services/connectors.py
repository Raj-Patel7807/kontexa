"""Domain service managing connector lifecycles, OAuth flows, and repository attachments."""

import logging
import secrets
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.connectors.base import (
    ConnectorRegistry,
    ConnectorType,
    default_registry,
)
from kontexa.connectors.crypto import decrypt_token, encrypt_token
from kontexa.connectors.github import GitHubConnector
from kontexa.connectors.linear import LinearConnector
from kontexa.core.config import Settings
from kontexa.core.config import settings as default_settings
from kontexa.core.exceptions import ResourceNotFoundError, ValidationError
from kontexa.core.security import read_signed_payload, sign_payload
from kontexa.database.models.audit import AuditLog
from kontexa.database.models.integrations import Integration
from kontexa.database.models.repositories import Repository
from kontexa.schemas.connectors import (
    ConnectedRepositoryResponse,
    ConnectorSummaryResponse,
    DiscoveredRepoResponse,
    LinkRepositoriesRequest,
    OAuthCallbackRequest,
    OAuthInitResponse,
)
from kontexa.services.workspaces import WorkspaceRole, WorkspaceService

logger = logging.getLogger(__name__)

CONNECTOR_STATE_TTL_SECONDS = 600


class ConnectorService:
    """Service managing external service connections, OAuth lifecycle, and repository links."""

    def __init__(
        self,
        db: AsyncSession,
        ws_service: WorkspaceService,
        registry: ConnectorRegistry | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.db = db
        self.ws_service = ws_service
        self.settings = settings or default_settings
        self.registry = registry or default_registry

        # Register default connectors if not already present
        try:
            self.registry.get(ConnectorType.GITHUB)
        except ValueError:
            self.registry.register(GitHubConnector(settings=self.settings))

        try:
            self.registry.get(ConnectorType.LINEAR)
        except ValueError:
            self.registry.register(LinearConnector(settings=self.settings))

    async def list_connectors(
        self,
        workspace_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> list[ConnectorSummaryResponse]:
        """List all connector types and their current connection status for the workspace."""
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user_id,
            required_role=WorkspaceRole.VIEWER,
        )

        query = select(Integration).where(
            Integration.workspace_id == workspace_id,
            Integration.deleted_at.is_(None),
            Integration.enabled.is_(True),
        )
        active_integrations = (await self.db.execute(query)).scalars().all()
        integration_by_type = {i.type: i for i in active_integrations}

        summaries: list[ConnectorSummaryResponse] = []
        for conn in self.registry.list_connectors():
            p_type = conn.provider_type
            active = integration_by_type.get(p_type.value)

            meta: dict[str, Any] = {}
            if active and active.config:
                meta = {
                    "account_login": active.config.get("account_login"),
                    "connected_scopes": active.config.get("scopes", []),
                }

            summaries.append(
                ConnectorSummaryResponse(
                    provider=p_type,
                    name=p_type.value.capitalize(),
                    capabilities=conn.capabilities,
                    is_connected=active is not None,
                    connection_id=active.id if active else None,
                    created_at=active.created_at if active else None,
                    metadata=meta,
                )
            )
        return summaries

    async def initiate_oauth(
        self,
        workspace_id: uuid.UUID,
        user_id: uuid.UUID,
        provider: ConnectorType,
        redirect_uri: str | None = None,
    ) -> OAuthInitResponse:
        """Generate OAuth authorization URL with workspace-verified anti-CSRF state."""
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user_id,
            required_role=WorkspaceRole.MEMBER,
        )

        connector = self.registry.get(provider)
        # Signed and expiring, so it cannot be forged or replayed for another workspace or user.
        state_token = sign_payload(
            {
                "ws": str(workspace_id),
                "user": str(user_id),
                "provider": provider.value,
                "nonce": secrets.token_urlsafe(16),
            },
            self.settings.csrf_secret,
            CONNECTOR_STATE_TTL_SECONDS,
        )

        auth_url_info = connector.get_authorization_url(
            state=state_token, redirect_uri=redirect_uri
        )

        return OAuthInitResponse(
            authorization_url=auth_url_info.authorization_url,
            state=state_token,
            provider=provider,
        )

    async def handle_oauth_callback(
        self,
        workspace_id: uuid.UUID,
        user_id: uuid.UUID,
        provider: ConnectorType,
        payload: OAuthCallbackRequest,
        redirect_uri: str | None = None,
    ) -> Integration:
        """Exchange authorization code for tokens, encrypt at rest, and persist integration."""
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user_id,
            required_role=WorkspaceRole.ADMIN,
        )

        state = read_signed_payload(payload.state, self.settings.csrf_secret)
        if (
            state is None
            or state.get("ws") != str(workspace_id)
            or state.get("user") != str(user_id)
            or state.get("provider") != provider.value
        ):
            raise ValidationError("Invalid or expired OAuth state. Please connect again.")

        connector = self.registry.get(provider)
        token_bundle = await connector.exchange_code_for_token(
            code=payload.code, redirect_uri=redirect_uri
        )

        # Encrypt access token using AES-GCM at rest
        encrypted_token = encrypt_token(
            token_bundle.access_token,
            key_material=self.settings.connector_encryption_key,
        )

        # Check if integration already exists for this workspace
        query = select(Integration).where(
            Integration.workspace_id == workspace_id,
            Integration.type == provider.value,
            Integration.deleted_at.is_(None),
        )
        integration = (await self.db.execute(query)).scalar_one_or_none()

        config_data = {
            "encrypted_token": encrypted_token,
            "scopes": token_bundle.scopes,
            "connected_by_user_id": str(user_id),
            "token_type": token_bundle.token_type,
        }

        if integration:
            integration.config = config_data
            integration.enabled = True
        else:
            integration = Integration(
                workspace_id=workspace_id,
                type=provider.value,
                config=config_data,
                enabled=True,
            )
            self.db.add(integration)

        await self.db.flush()

        # Emit audit log for connector attachment
        audit_entry = AuditLog(
            workspace_id=workspace_id,
            user_id=user_id,
            action=f"connector.{provider.value}.connected",
            table_name="integrations",
            record_id=integration.id,
            changes={"scopes": token_bundle.scopes},
        )
        self.db.add(audit_entry)
        await self.db.flush()

        return integration

    async def disconnect(
        self,
        workspace_id: uuid.UUID,
        user_id: uuid.UUID,
        provider: ConnectorType,
    ) -> None:
        """Disconnect provider, revoke token, and soft-delete integration."""
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user_id,
            required_role=WorkspaceRole.ADMIN,
        )

        query = select(Integration).where(
            Integration.workspace_id == workspace_id,
            Integration.type == provider.value,
            Integration.deleted_at.is_(None),
        )
        integration = (await self.db.execute(query)).scalar_one_or_none()
        if not integration:
            raise ResourceNotFoundError(f"Integration '{provider.value}' not found in workspace.")

        # Attempt token revocation at provider
        if integration.config and "encrypted_token" in integration.config:
            try:
                decrypted = decrypt_token(
                    integration.config["encrypted_token"],
                    key_material=self.settings.connector_encryption_key,
                )
                connector = self.registry.get(provider)
                await connector.revoke_token(decrypted)
            except Exception as e:
                logger.warning("Revocation during disconnect threw warning: %s", e)

        # Soft delete integration
        integration.deleted_at = datetime.now(UTC)
        integration.enabled = False

        # Emit audit log
        audit_entry = AuditLog(
            workspace_id=workspace_id,
            user_id=user_id,
            action=f"connector.{provider.value}.disconnected",
            table_name="integrations",
            record_id=integration.id,
            changes={"enabled": False},
        )
        self.db.add(audit_entry)
        await self.db.flush()

    async def list_remote_repositories(
        self,
        workspace_id: uuid.UUID,
        user_id: uuid.UUID,
        provider: ConnectorType = ConnectorType.GITHUB,
    ) -> list[DiscoveredRepoResponse]:
        """Fetch remote repositories available to link via active integration."""
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user_id,
            required_role=WorkspaceRole.MEMBER,
        )

        query = select(Integration).where(
            Integration.workspace_id == workspace_id,
            Integration.type == provider.value,
            Integration.deleted_at.is_(None),
            Integration.enabled.is_(True),
        )
        integration = (await self.db.execute(query)).scalar_one_or_none()
        if not integration or not integration.config or "encrypted_token" not in integration.config:
            raise ResourceNotFoundError(
                f"No active connection found for provider '{provider.value}'."
            )

        decrypted_token = decrypt_token(
            integration.config["encrypted_token"],
            key_material=self.settings.connector_encryption_key,
        )

        connector = self.registry.get(provider)
        discovered = await connector.list_repositories(decrypted_token)

        # Check existing linked repositories in this workspace
        repo_query = select(Repository).where(
            Repository.workspace_id == workspace_id,
            Repository.deleted_at.is_(None),
        )
        linked_repos = (await self.db.execute(repo_query)).scalars().all()
        linked_by_remote_id = {r.remote_id: r for r in linked_repos}

        responses: list[DiscoveredRepoResponse] = []
        for r in discovered:
            is_linked = r.remote_id in linked_by_remote_id
            linked_project = linked_by_remote_id[r.remote_id].project_id if is_linked else None
            responses.append(
                DiscoveredRepoResponse(
                    remote_id=r.remote_id,
                    name=r.name,
                    full_name=r.full_name,
                    default_branch=r.default_branch,
                    clone_url=r.clone_url,
                    private=r.private,
                    description=r.description,
                    is_linked=is_linked,
                    linked_project_id=linked_project,
                )
            )
        return responses

    async def link_repositories(
        self,
        workspace_id: uuid.UUID,
        user_id: uuid.UUID,
        request: LinkRepositoriesRequest,
        provider: ConnectorType = ConnectorType.GITHUB,
    ) -> list[ConnectedRepositoryResponse]:
        """Attach selected remote repositories to a project."""
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user_id,
            required_role=WorkspaceRole.MEMBER,
        )
        # Ensure target project belongs to workspace
        await self.ws_service.get_project(
            workspace_id=workspace_id,
            project_id=request.project_id,
            user_id=user_id,
        )

        # Lookup integration ID
        query = select(Integration.id).where(
            Integration.workspace_id == workspace_id,
            Integration.type == provider.value,
            Integration.deleted_at.is_(None),
            Integration.enabled.is_(True),
        )
        integration_id = (await self.db.execute(query)).scalar_one_or_none()

        linked_records: list[ConnectedRepositoryResponse] = []
        for item in request.repositories:
            # Check if repository is already linked
            existing_query = select(Repository).where(
                Repository.project_id == request.project_id,
                Repository.full_name == item.full_name,
                Repository.deleted_at.is_(None),
            )
            existing = (await self.db.execute(existing_query)).scalar_one_or_none()
            if existing:
                linked_records.append(ConnectedRepositoryResponse.model_validate(existing))
                continue

            repo = Repository(
                workspace_id=workspace_id,
                project_id=request.project_id,
                integration_id=integration_id,
                remote_id=item.remote_id,
                name=item.name,
                full_name=item.full_name,
                default_branch=item.default_branch,
                clone_url=item.clone_url,
                status="connected",
            )
            self.db.add(repo)
            await self.db.flush()

            # Record audit
            self.db.add(
                AuditLog(
                    workspace_id=workspace_id,
                    user_id=user_id,
                    action="repository.linked",
                    table_name="repositories",
                    record_id=repo.id,
                    changes={"full_name": item.full_name, "project_id": str(request.project_id)},
                )
            )
            linked_records.append(ConnectedRepositoryResponse.model_validate(repo))

        await self.db.flush()
        return linked_records
