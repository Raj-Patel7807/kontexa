"""Service orchestrating repository synchronization, file tree diffing, and incremental updates."""

import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.ai.gateway import AIGateway
from kontexa.ai.interfaces import EmbeddingRequest
from kontexa.code.chunker import CodeAwareChunker, CodeChunk
from kontexa.code.parser import parse_code_file
from kontexa.connectors.base import ConnectorType, default_registry
from kontexa.connectors.crypto import decrypt_token
from kontexa.connectors.filters import is_path_indexable
from kontexa.connectors.github import GitHubConnector
from kontexa.core.config import Settings
from kontexa.core.config import settings as default_settings
from kontexa.core.exceptions import ResourceNotFoundError
from kontexa.database.models.audit import AuditLog
from kontexa.database.models.documents import Document, DocumentChunk, DocumentVersion
from kontexa.database.models.integrations import Integration
from kontexa.database.models.repositories import Repository
from kontexa.database.models.sync_jobs import SyncJob
from kontexa.knowledge.chunker import SlidingWindowChunker
from kontexa.knowledge.extractors import normalize_text_content
from kontexa.schemas.sync import SyncJobResponse
from kontexa.services.workspaces import WorkspaceRole, WorkspaceService

logger = logging.getLogger(__name__)

REPO_SYNC_JOB = "github_repo_sync"


class RepositorySyncService:
    """Orchestrates repository indexing, tree enumeration, and provenance tracking."""

    def __init__(
        self,
        db: AsyncSession,
        ws_service: WorkspaceService,
        ai_gateway: AIGateway | None = None,
        chunker: SlidingWindowChunker | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.db = db
        self.ws_service = ws_service
        self.ai_gateway = ai_gateway or AIGateway()
        self.chunker = chunker or SlidingWindowChunker(target_tokens=400, overlap_tokens=40)
        self.code_chunker = CodeAwareChunker(target_lines=40, overlap_lines=8)
        self.settings = settings or default_settings

        # Ensure GitHub connector is registered in registry
        try:
            default_registry.get(ConnectorType.GITHUB)
        except ValueError:
            default_registry.register(GitHubConnector(settings=self.settings))

    async def list_repository_jobs(
        self,
        workspace_id: uuid.UUID,
        repository_id: uuid.UUID,
        user_id: uuid.UUID,
        limit: int = 20,
    ) -> list[SyncJobResponse]:
        """Fetch historical sync jobs for a repository."""
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user_id,
            required_role=WorkspaceRole.VIEWER,
        )

        query = (
            select(SyncJob)
            .where(
                SyncJob.workspace_id == workspace_id,
                SyncJob.job_type == "github_repo_sync",
            )
            .order_by(desc(SyncJob.created_at))
            .limit(limit)
        )
        jobs = (await self.db.execute(query)).scalars().all()
        # Filter jobs referencing this repository
        repo_jobs = [
            j
            for j in jobs
            if j.metadata_ and j.metadata_.get("repository_id") == str(repository_id)
        ]
        return [
            SyncJobResponse(
                id=j.id,
                workspace_id=j.workspace_id,
                project_id=j.project_id,
                job_type=j.job_type,
                status=j.status,
                trigger=j.trigger,
                started_at=j.started_at,
                ended_at=j.ended_at,
                records_processed=j.records_processed,
                error_message=j.error_message,
                metadata=j.metadata_ or {},
                created_at=j.created_at,
            )
            for j in repo_jobs
        ]

    async def list_project_repositories(
        self,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> list[Repository]:
        """List the repositories linked to a project, newest first."""
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user_id,
            required_role=WorkspaceRole.VIEWER,
        )
        query = (
            select(Repository)
            .where(
                Repository.workspace_id == workspace_id,
                Repository.project_id == project_id,
                Repository.deleted_at.is_(None),
            )
            .order_by(desc(Repository.created_at))
        )
        return list((await self.db.execute(query)).scalars().all())

    async def sync_repository(
        self,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        repository_id: uuid.UUID,
        user_id: uuid.UUID,
        force_reindex: bool = False,
        trigger: str = "manual",
    ) -> SyncJobResponse:
        """Queue a repository sync for the worker and return the pending job.

        If a sync for the repository is already pending or running, that job is returned
        instead of queuing a duplicate.
        """
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user_id,
            required_role=WorkspaceRole.MEMBER,
        )
        await self.ws_service.get_project(
            workspace_id=workspace_id,
            project_id=project_id,
            user_id=user_id,
        )
        repository = await self._get_repository(workspace_id, repository_id, project_id)
        integration = await self._get_integration(repository)

        return await self._enqueue(repository, integration, force_reindex, trigger, user_id)

    async def enqueue_for_push(self, repo_full_name: str, ref: str) -> int:
        """Queue syncs for every linked copy of a repository after a push to its default branch.

        Duplicate or out-of-order deliveries are harmless: an already queued job is reused,
        and a sync always indexes the branch's latest commit, never the pushed one.
        """
        stmt = select(Repository).where(
            Repository.full_name == repo_full_name,
            Repository.deleted_at.is_(None),
        )
        queued = 0
        for repository in (await self.db.execute(stmt)).scalars().all():
            if ref != f"refs/heads/{repository.default_branch}":
                continue
            try:
                integration = await self._get_integration(repository)
            except ResourceNotFoundError:
                continue
            await self._enqueue(repository, integration, False, "webhook", None)
            queued += 1
        return queued

    async def _enqueue(
        self,
        repository: Repository,
        integration: Integration,
        force_reindex: bool,
        trigger: str,
        user_id: uuid.UUID | None,
    ) -> SyncJobResponse:
        active_query = select(SyncJob).where(
            SyncJob.workspace_id == repository.workspace_id,
            SyncJob.job_type == REPO_SYNC_JOB,
            SyncJob.status.in_(["pending", "running"]),
        )
        for job in (await self.db.execute(active_query)).scalars().all():
            same_repo = (job.metadata_ or {}).get("repository_id") == str(repository.id)
            if same_repo and job.status in ("pending", "running"):
                return self._job_response(job)

        sync_job = SyncJob(
            workspace_id=repository.workspace_id,
            project_id=repository.project_id,
            integration_id=integration.id,
            job_type=REPO_SYNC_JOB,
            status="pending",
            trigger=trigger,
            records_processed=0,
            metadata_={
                "repository_id": str(repository.id),
                "repo_name": repository.full_name,
                "force_reindex": force_reindex,
                "requested_by": str(user_id) if user_id else None,
            },
        )
        self.db.add(sync_job)
        repository.status = "queued"
        await self.db.flush()
        return self._job_response(sync_job)

    async def run_sync_job(self, sync_job: SyncJob) -> SyncJobResponse:
        """Index the repository named by a claimed job (called by the worker).

        Incremental: unchanged commits and blob SHAs are skipped, so re-running a job after
        a crash or duplicate delivery does not duplicate documents. Repository code is never
        executed. On error the exception propagates; the worker records retry/dead-letter.
        """
        meta = sync_job.metadata_ or {}
        workspace_id = sync_job.workspace_id
        project_id = sync_job.project_id
        force_reindex = bool(meta.get("force_reindex", False))
        requested_by = meta.get("requested_by")
        user_id = uuid.UUID(requested_by) if requested_by else None

        repository = await self._get_repository(
            workspace_id, uuid.UUID(str(meta["repository_id"])), project_id
        )
        integration = await self._get_integration(repository)
        access_token = decrypt_token(
            integration.config["encrypted_token"] if integration.config else "",
            key_material=self.settings.connector_encryption_key,
        )

        sync_job.status = "running"
        sync_job.started_at = sync_job.started_at or datetime.now(UTC)
        repository.status = "indexing"
        await self.db.flush()

        # Parse owner and repo name (e.g. 'kontexa/core')
        parts = repository.full_name.split("/")
        owner = parts[0] if len(parts) > 1 else "unknown"
        repo_name = parts[1] if len(parts) > 1 else repository.name

        connector = default_registry.get(ConnectorType.GITHUB)

        try:
            # 4. Fetch latest commit metadata
            commit_meta = await connector.get_latest_commit(
                access_token=access_token,
                owner=owner,
                repo=repo_name,
                branch=repository.default_branch,
            )

            last_indexed_commit = (
                repository.index_metadata.get("last_commit_sha")
                if repository.index_metadata
                else None
            )

            # Check for fast-path incremental no-op
            if not force_reindex and last_indexed_commit and last_indexed_commit == commit_meta.sha:
                logger.info(
                    "Repository %s already up to date at commit %s; skipping sync.",
                    repository.full_name,
                    commit_meta.sha,
                )
                sync_job.status = "completed"
                sync_job.ended_at = datetime.now(UTC)
                sync_job.metadata_ = {
                    **(sync_job.metadata_ or {}),
                    "message": "Repository up to date; zero changes detected.",
                }
                repository.status = "indexed"
                repository.last_synced_at = datetime.now(UTC)
                await self.db.flush()

                return self._job_response(sync_job)

            # 5. Enumerate Git file tree
            tree_entries = await connector.get_repository_tree(
                access_token=access_token,
                owner=owner,
                repo=repo_name,
                tree_sha=commit_meta.sha,
            )

            # 6. Filter indexable tree entries
            indexable_entries = []
            for entry in tree_entries:
                if entry.type != "blob":
                    continue
                filter_res = is_path_indexable(entry.path, size_bytes=entry.size)
                if filter_res.should_index:
                    indexable_entries.append(entry)

            # Map of known blob SHAs to avoid redundant re-indexing
            previous_blob_map: dict[str, str] = (
                repository.index_metadata.get("blob_shas", {})
                if repository.index_metadata and not force_reindex
                else {}
            )

            new_blob_map: dict[str, str] = {}
            indexed_files_count = 0

            # 7. Index files
            for entry in indexable_entries:
                new_blob_map[entry.path] = entry.sha

                # Incremental check: if blob SHA has not changed, retain existing document
                if not force_reindex and previous_blob_map.get(entry.path) == entry.sha:
                    continue

                # Fetch blob raw content
                blob_content = await connector.get_blob_content(
                    access_token=access_token,
                    owner=owner,
                    repo=repo_name,
                    file_sha=entry.sha,
                    path=entry.path,
                )

                normalized = normalize_text_content(blob_content.content)
                code_chunks: list[CodeChunk] = self.code_chunker.chunk_file(
                    path=entry.path, code=normalized
                )

                # Generate vector embeddings for chunks
                chunk_texts = [c.content for c in code_chunks]
                embeddings: list[list[float]] = []
                if chunk_texts:
                    try:
                        emb_res = await self.ai_gateway.generate_embeddings(
                            EmbeddingRequest(texts=chunk_texts)
                        )
                        embeddings = emb_res.embeddings
                    except Exception as emb_err:
                        logger.warning(
                            "Embeddings generation warning for %s: %s", entry.path, emb_err
                        )

                # Parse file-level symbols for metadata
                parsed_meta = parse_code_file(entry.path, normalized)

                # Persist as Document record with provenance metadata
                doc_title = f"{repository.name}/{entry.path}"
                doc_metadata = {
                    "source_type": "repository",
                    "provider": "github",
                    "repository_id": str(repository.id),
                    "repository_full_name": repository.full_name,
                    "branch": repository.default_branch,
                    "path": entry.path,
                    "commit_sha": commit_meta.sha,
                    "blob_sha": entry.sha,
                    "size_bytes": blob_content.size_bytes,
                    "language": parsed_meta.language,
                    "symbols": [s.name for s in parsed_meta.symbols],
                    "imports": parsed_meta.imports,
                    "indexed_at": datetime.now(UTC).isoformat(),
                }

                # Check if Document record for this path exists
                doc_query = select(Document).where(
                    Document.workspace_id == workspace_id,
                    Document.project_id == project_id,
                    Document.title == doc_title,
                )
                document = (await self.db.execute(doc_query)).scalar_one_or_none()
                if not document:
                    document = Document(
                        workspace_id=workspace_id,
                        project_id=project_id,
                        title=doc_title,
                        metadata_=doc_metadata,
                    )
                    self.db.add(document)
                    await self.db.flush()
                else:
                    document.metadata_ = doc_metadata

                # Create DocumentVersion snapshot
                version = DocumentVersion(
                    document_id=document.id,
                    content=normalized,
                )
                self.db.add(version)
                await self.db.flush()
                await self._prune_old_chunks(document.id, version.id)

                # Add chunks with exact line range headers
                for i, c in enumerate(code_chunks):
                    emb = embeddings[i] if i < len(embeddings) else None
                    # Embed line range annotation into content header for unambiguous retrieval
                    annotated_content = (
                        f"// File: {entry.path} (Lines {c.line_start}-{c.line_end})\n{c.content}"
                    )
                    chunk_rec = DocumentChunk(
                        document_version_id=version.id,
                        chunk_index=c.chunk_index,
                        content=annotated_content,
                        embedding=emb,
                    )
                    self.db.add(chunk_rec)

                indexed_files_count += 1

            known_paths = (repository.index_metadata or {}).get("blob_shas", {})
            await self._delete_removed_files(repository, set(known_paths) - set(new_blob_map))

            # 8. Update Repository state and provenance
            repository.status = "indexed"
            repository.last_synced_at = datetime.now(UTC)
            repository.index_metadata = {
                "last_commit_sha": commit_meta.sha,
                "last_commit_message": commit_meta.message,
                "last_commit_author": commit_meta.author,
                "last_commit_date": commit_meta.committed_at,
                "total_files_in_tree": len(tree_entries),
                "indexable_files": len(indexable_entries),
                "blob_shas": new_blob_map,
            }

            # Finalize SyncJob
            sync_job.status = "completed"
            sync_job.ended_at = datetime.now(UTC)
            sync_job.records_processed = indexed_files_count
            sync_job.metadata_ = {
                **(sync_job.metadata_ or {}),
                "commit_sha": commit_meta.sha,
                "indexed_files": indexed_files_count,
                "total_eligible_files": len(indexable_entries),
            }

            # Record audit
            self.db.add(
                AuditLog(
                    workspace_id=workspace_id,
                    user_id=user_id,
                    action="repository.synced",
                    table_name="repositories",
                    record_id=repository.id,
                    changes={
                        "commit_sha": commit_meta.sha,
                        "indexed_files": indexed_files_count,
                    },
                )
            )

            await self.db.flush()

            return self._job_response(sync_job)

        except Exception as e:
            logger.error("Repository sync failed for %s: %s", repository.full_name, e)
            raise

    async def _get_repository(
        self, workspace_id: uuid.UUID, repository_id: uuid.UUID, project_id: uuid.UUID | None
    ) -> Repository:
        repo_query = select(Repository).where(
            Repository.id == repository_id,
            Repository.workspace_id == workspace_id,
            Repository.project_id == project_id,
            Repository.deleted_at.is_(None),
        )
        repository = (await self.db.execute(repo_query)).scalar_one_or_none()
        if not repository:
            raise ResourceNotFoundError(f"Repository {repository_id} not found.")
        return repository

    async def _get_integration(self, repository: Repository) -> Integration:
        """Find the enabled GitHub integration for a repository within its workspace."""
        conditions = [
            Integration.workspace_id == repository.workspace_id,
            Integration.deleted_at.is_(None),
            Integration.enabled.is_(True),
        ]
        if repository.integration_id:
            conditions.append(Integration.id == repository.integration_id)
        else:
            conditions.append(Integration.type == ConnectorType.GITHUB.value)
        integration = (
            await self.db.execute(select(Integration).where(*conditions))
        ).scalar_one_or_none()
        if not integration or not integration.config or "encrypted_token" not in integration.config:
            raise ResourceNotFoundError("Active GitHub integration credentials not found.")
        return integration

    async def _prune_old_chunks(self, document_id: uuid.UUID, keep_version_id: uuid.UUID) -> None:
        """Drop chunks of a file's older versions so retrieval only sees current code."""
        old_versions = select(DocumentVersion.id).where(
            DocumentVersion.document_id == document_id,
            DocumentVersion.id != keep_version_id,
        )
        await self.db.execute(
            delete(DocumentChunk).where(DocumentChunk.document_version_id.in_(old_versions))
        )

    async def _delete_removed_files(self, repository: Repository, paths: set[str]) -> None:
        """Delete documents (and, by cascade, versions and chunks) of files no longer in Git."""
        if not paths:
            return
        await self.db.execute(
            delete(Document).where(
                Document.workspace_id == repository.workspace_id,
                Document.project_id == repository.project_id,
                Document.title.in_([f"{repository.name}/{path}" for path in paths]),
            )
        )

    @staticmethod
    def _job_response(job: SyncJob) -> SyncJobResponse:
        return SyncJobResponse(
            id=job.id,
            workspace_id=job.workspace_id,
            project_id=job.project_id,
            job_type=job.job_type,
            status=job.status,
            trigger=job.trigger,
            started_at=job.started_at,
            ended_at=job.ended_at,
            records_processed=job.records_processed,
            error_message=job.error_message,
            metadata=job.metadata_ or {},
            created_at=job.created_at,
        )
