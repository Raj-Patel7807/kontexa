"""Domain service for workspace data export and retention/deletion policy enforcement."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.core.exceptions import ResourceNotFoundError
from kontexa.database.models.audit import AuditLog
from kontexa.database.models.integrations import Integration
from kontexa.database.models.projects import Project
from kontexa.database.models.repositories import Repository
from kontexa.database.models.users import User
from kontexa.database.models.workspaces import Workspace
from kontexa.schemas.workspaces import WorkspaceRole
from kontexa.services.workspaces import WorkspaceService


class PrivacyService:
    """Handles workspace data export and compliant soft-deletion/purge workflows."""

    def __init__(self, db: AsyncSession, ws_service: WorkspaceService) -> None:
        self.db = db
        self.ws_service = ws_service

    async def export_workspace_data(self, workspace_id: uuid.UUID, user: User) -> dict[str, Any]:
        """Export workspace metadata, projects, repositories, and audit logs for ADMINs.

        Explicitly strips encrypted tokens and credentials from integration records.
        """
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user.id,
            required_role=WorkspaceRole.ADMIN,
        )

        ws = (
            await self.db.execute(
                select(Workspace).where(
                    Workspace.id == workspace_id, Workspace.deleted_at.is_(None)
                )
            )
        ).scalar_one_or_none()
        if not ws:
            raise ResourceNotFoundError(f"Workspace '{workspace_id}' not found.")

        projects = (
            (
                await self.db.execute(
                    select(Project).where(
                        Project.workspace_id == workspace_id, Project.deleted_at.is_(None)
                    )
                )
            )
            .scalars()
            .all()
        )

        repos = (
            (
                await self.db.execute(
                    select(Repository).where(
                        Repository.workspace_id == workspace_id, Repository.deleted_at.is_(None)
                    )
                )
            )
            .scalars()
            .all()
        )

        integrations = (
            (
                await self.db.execute(
                    select(Integration).where(
                        Integration.workspace_id == workspace_id, Integration.deleted_at.is_(None)
                    )
                )
            )
            .scalars()
            .all()
        )

        audits = (
            (
                await self.db.execute(
                    select(AuditLog)
                    .where(AuditLog.workspace_id == workspace_id)
                    .order_by(AuditLog.created_at.desc())
                    .limit(200)
                )
            )
            .scalars()
            .all()
        )

        audit_entry = AuditLog(
            workspace_id=workspace_id,
            user_id=user.id,
            action="workspace.privacy.exported",
            table_name="workspaces",
            record_id=workspace_id,
            changes={"exported_by": str(user.id)},
        )
        self.db.add(audit_entry)
        await self.db.commit()

        return {
            "exported_at": datetime.now(UTC).isoformat(),
            "workspace": {
                "id": str(ws.id),
                "name": ws.name,
                "slug": ws.slug,
                "created_at": ws.created_at.isoformat() if ws.created_at else None,
            },
            "projects": [{"id": str(p.id), "name": p.name, "slug": p.slug} for p in projects],
            "repositories": [
                {"id": str(r.id), "full_name": r.full_name, "default_branch": r.default_branch}
                for r in repos
            ],
            "integrations": [
                {"id": str(i.id), "type": i.type, "enabled": i.enabled} for i in integrations
            ],
            "audit_logs": [
                {
                    "id": a.id,
                    "action": a.action,
                    "table_name": a.table_name,
                    "created_at": a.created_at.isoformat() if a.created_at else None,
                }
                for a in audits
            ],
        }

    async def purge_workspace_data(self, workspace_id: uuid.UUID, user: User) -> dict[str, str]:
        """Soft-delete workspace, projects, repositories, and disable integrations."""
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user.id,
            required_role=WorkspaceRole.OWNER,
        )

        ws = (
            await self.db.execute(
                select(Workspace).where(
                    Workspace.id == workspace_id, Workspace.deleted_at.is_(None)
                )
            )
        ).scalar_one_or_none()
        if not ws:
            raise ResourceNotFoundError(f"Workspace '{workspace_id}' not found.")

        now = datetime.now(UTC)
        ws.deleted_at = now

        projects = (
            (
                await self.db.execute(
                    select(Project).where(
                        Project.workspace_id == workspace_id, Project.deleted_at.is_(None)
                    )
                )
            )
            .scalars()
            .all()
        )
        for p in projects:
            p.deleted_at = now

        repos = (
            (
                await self.db.execute(
                    select(Repository).where(
                        Repository.workspace_id == workspace_id, Repository.deleted_at.is_(None)
                    )
                )
            )
            .scalars()
            .all()
        )
        for r in repos:
            r.deleted_at = now

        integrations = (
            (
                await self.db.execute(
                    select(Integration).where(
                        Integration.workspace_id == workspace_id, Integration.deleted_at.is_(None)
                    )
                )
            )
            .scalars()
            .all()
        )
        for integ in integrations:
            integ.enabled = False
            integ.config = None
            integ.deleted_at = now

        audit_entry = AuditLog(
            workspace_id=workspace_id,
            user_id=user.id,
            action="workspace.privacy.purged",
            table_name="workspaces",
            record_id=workspace_id,
            changes={"purged_at": now.isoformat()},
        )
        self.db.add(audit_entry)
        await self.db.commit()

        return {"status": "purged", "workspace_id": str(workspace_id)}
