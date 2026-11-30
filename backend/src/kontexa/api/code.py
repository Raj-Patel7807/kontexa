"""FastAPI route handlers for repository code intelligence, symbol search, and Q&A."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, status

from kontexa.api.deps import (
    get_code_search_service,
    get_current_user,
    require_csrf,
)
from kontexa.database.models.users import User
from kontexa.schemas.code import (
    CodeAnswerResponse,
    CodeQuestionRequest,
    CodeSearchRequest,
    CodeSearchResponse,
)
from kontexa.services.code import CodeSearchService

router = APIRouter(
    prefix="/workspaces/{workspace_id}/projects/{project_id}/code",
    tags=["Code Intelligence & Search"],
)


@router.post(
    "/search",
    response_model=CodeSearchResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf)],
    summary="Semantic code search and symbol lookup",
)
async def search_codebase(
    workspace_id: Annotated[uuid.UUID, Path(description="Target workspace identifier")],
    project_id: Annotated[uuid.UUID, Path(description="Target project identifier")],
    payload: CodeSearchRequest,
    user: Annotated[User, Depends(get_current_user)],
    code_service: Annotated[CodeSearchService, Depends(get_code_search_service)],
) -> CodeSearchResponse:
    """Retrieve code snippets with exact line ranges and symbol annotations."""
    return await code_service.search_code(
        workspace_id=workspace_id,
        project_id=project_id,
        user_id=user.id,
        request=payload,
    )


@router.post(
    "/query",
    response_model=CodeAnswerResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf)],
    summary="Ask technical questions about the codebase",
)
async def ask_codebase_question(
    workspace_id: Annotated[uuid.UUID, Path(description="Target workspace identifier")],
    project_id: Annotated[uuid.UUID, Path(description="Target project identifier")],
    payload: CodeQuestionRequest,
    user: Annotated[User, Depends(get_current_user)],
    code_service: Annotated[CodeSearchService, Depends(get_code_search_service)],
) -> CodeAnswerResponse:
    """Provide grounded architectural answers citing exact files and line ranges."""
    return await code_service.answer_codebase_question(
        workspace_id=workspace_id,
        project_id=project_id,
        user_id=user.id,
        request=payload,
    )
