"""FastAPI route handlers for RAG retrieval and grounded question answering."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, status

from kontexa.api.deps import (
    get_current_user,
    get_rag_service,
    require_csrf,
)
from kontexa.database.models.users import User
from kontexa.schemas.rag import (
    RAGAnswerResponse,
    RAGQueryRequest,
    RAGRetrievalResponse,
)
from kontexa.services.rag import RAGService

router = APIRouter(
    prefix="/workspaces/{workspace_id}/projects/{project_id}/rag",
    tags=["RAG & Retrieval"],
)


@router.post(
    "/retrieve",
    response_model=RAGRetrievalResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf)],
    summary="Retrieve ranked citations without synthesis",
)
async def retrieve_sources(
    workspace_id: Annotated[uuid.UUID, Path(description="Target workspace identifier")],
    project_id: Annotated[uuid.UUID, Path(description="Target project identifier")],
    payload: RAGQueryRequest,
    user: Annotated[User, Depends(get_current_user)],
    rag_service: Annotated[RAGService, Depends(get_rag_service)],
) -> RAGRetrievalResponse:
    """Execute hybrid search across project knowledge documents, returning ranked citations."""
    return await rag_service.retrieve_context(
        workspace_id=workspace_id,
        project_id=project_id,
        user_id=user.id,
        request=payload,
    )


@router.post(
    "/query",
    response_model=RAGAnswerResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf)],
    summary="Generate grounded answer with source citations",
)
async def query_rag(
    workspace_id: Annotated[uuid.UUID, Path(description="Target workspace identifier")],
    project_id: Annotated[uuid.UUID, Path(description="Target project identifier")],
    payload: RAGQueryRequest,
    user: Annotated[User, Depends(get_current_user)],
    rag_service: Annotated[RAGService, Depends(get_rag_service)],
) -> RAGAnswerResponse:
    """Answer questions strictly grounded on retrieved project knowledge."""
    return await rag_service.answer_query(
        workspace_id=workspace_id,
        project_id=project_id,
        user_id=user.id,
        request=payload,
    )
