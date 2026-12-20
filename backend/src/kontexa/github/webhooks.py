"""Verify and process GitHub webhook deliveries."""

import hashlib
import hmac
import logging

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.analysis.service import AnalysisService
from kontexa.core.config import Settings
from kontexa.database.models import Repository, WebhookDelivery
from kontexa.repositories.service import RepositoryService

logger = logging.getLogger(__name__)


def valid_signature(body: bytes, signature: str | None, secret: str) -> bool:
    """Check the X-Hub-Signature-256 header in constant time."""
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")


async def process_delivery(
    db: AsyncSession, settings: Settings, delivery_id: str, event: str, payload: dict
) -> str:
    """Queue the work a delivery asks for. Redeliveries are recognised by their id."""
    stmt = (
        insert(WebhookDelivery)
        .values(delivery_id=delivery_id[:100], event=event[:50])
        .on_conflict_do_nothing()
        .returning(WebhookDelivery.delivery_id)
    )
    if (await db.execute(stmt)).scalar_one_or_none() is None:
        return "duplicate"
    name = (payload.get("repository") or {}).get("full_name")
    if event not in {"push", "pull_request"} or not name:
        return "ignored"
    repositories = (
        await db.execute(select(Repository).where(Repository.full_name == name))
    ).scalars()
    queued = 0
    for repo in repositories:
        if event == "push" and payload.get("ref") == f"refs/heads/{repo.branch}":
            await RepositoryService(db, settings).sync(repo)
            queued += 1
        elif (
            event == "pull_request"
            and payload.get("action") in {"opened", "synchronize", "reopened"}
            and repo.settings.get("auto_review")
            and repo.indexed_commit
        ):
            await AnalysisService(db, settings).create(
                repo, None, "review", {"pull": int(payload["number"])}
            )
            queued += 1
    logger.info("Webhook %s for %s queued %d jobs", event, name, queued)
    return "queued" if queued else "ignored"
