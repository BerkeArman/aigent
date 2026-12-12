from __future__ import annotations

from fastapi import Depends, FastAPI, Header, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.schemas.api import (
    DecisionRequest,
    ProjectCreateRequest,
    ProjectResponse,
    RunCreateRequest,
    RunStatusResponse,
)
from app.security.rbac import AccessDeniedError
from app.services.run_manager import control_plane

app = FastAPI(
    title="AIGENT Control Plane",
    version="0.4.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_current_user(
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
) -> str:
    """Extract and validate required X-User-Id header for RBAC enforcement."""
    if not x_user_id or not x_user_id.strip():
        raise AccessDeniedError("Missing required X-User-Id header.")
    return x_user_id.strip()


@app.exception_handler(AccessDeniedError)
async def access_denied_handler(
    _request: Request, exc: AccessDeniedError
) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_403_FORBIDDEN,
        content={"detail": str(exc)},
    )


@app.exception_handler(KeyError)
async def not_found_handler(_request: Request, exc: KeyError) -> JSONResponse:
    detail = str(exc.args[0]) if exc.args else str(exc)
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": detail},
    )


@app.exception_handler(ValueError)
async def bad_request_handler(_request: Request, exc: ValueError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"detail": str(exc)},
    )


@app.exception_handler(RuntimeError)
async def conflict_handler(_request: Request, exc: RuntimeError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={"detail": str(exc)},
    )


@app.get("/api/health", status_code=status.HTTP_200_OK)
def health_check() -> dict[str, str]:
    """Return Control Plane health and configured local Ollama endpoint."""
    return {
        "status": "ok",
        "ollama_base_url": settings.ollama_base_url,
    }


@app.post(
    "/api/projects",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_project(
    payload: ProjectCreateRequest,
    user_id: str = Depends(get_current_user),
) -> ProjectResponse:
    """Initialize a new sandboxed project with an immutable FrameworkLock."""
    return control_plane.create_project(user_id=user_id, req=payload)


@app.get(
    "/api/projects",
    response_model=list[ProjectResponse],
    status_code=status.HTTP_200_OK,
)
def list_projects(
    user_id: str = Depends(get_current_user),
) -> list[ProjectResponse]:
    """List projects authorized for the current X-User-Id."""
    return control_plane.list_projects(user_id=user_id)


@app.post(
    "/api/runs",
    response_model=RunStatusResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_run(
    payload: RunCreateRequest,
    user_id: str = Depends(get_current_user),
) -> RunStatusResponse:
    """Launch a non-blocking AigentFlow run on a background daemon thread."""
    return control_plane.start_run(
        user_id=user_id,
        project_id=payload.project_id,
        epic_prompt=payload.epic_prompt,
    )


@app.get(
    "/api/runs/{run_id}",
    response_model=RunStatusResponse,
    status_code=status.HTTP_200_OK,
)
def get_run(
    run_id: str,
    user_id: str = Depends(get_current_user),
) -> RunStatusResponse:
    """Poll live AigentState, pending_diff, qa_report, and change_summary for a run."""
    return control_plane.get_run(user_id=user_id, run_id=run_id)


@app.post(
    "/api/runs/{run_id}/decision",
    response_model=RunStatusResponse,
    status_code=status.HTTP_200_OK,
)
def decide_run(
    run_id: str,
    payload: DecisionRequest,
    user_id: str = Depends(get_current_user),
) -> RunStatusResponse:
    """Approve & merge or reject & rollback a paused run at the HITL approval gate."""
    return control_plane.decide_run(
        user_id=user_id,
        run_id=run_id,
        action=payload.action,
        commit_message=payload.commit_message,
    )
