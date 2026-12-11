from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

from app.schemas.state import FrameworkLock, RunStage


class ProjectCreateRequest(BaseModel):
    """Request payload to initialize a new sandboxed project with an immutable FrameworkLock."""

    project_id: str = Field(min_length=1, description="Unique project identifier")
    target_framework: Literal["FastAPI", "Next.js", "Spring Boot", "Express"]
    architecture_pattern: Literal[
        "Clean Architecture", "MVC", "Hexagonal", "Modular Monolith"
    ]
    language: str = Field(
        min_length=1, description="Primary programming language for the project"
    )


class ProjectResponse(BaseModel):
    """Project metadata returned by the Control Plane."""

    project_id: str
    lock: FrameworkLock
    owner_id: str


class RunCreateRequest(BaseModel):
    """Request payload to launch an asynchronous AigentFlow run."""

    project_id: str = Field(min_length=1)
    epic_prompt: str = Field(min_length=1)


class RunStatusResponse(BaseModel):
    """Live snapshot of an AigentFlow run state for polling and HITL review."""

    run_id: str
    project_id: str
    user_id: str
    stage: RunStage
    lock: FrameworkLock
    retry_count: int = 0
    qa_passed: bool = False
    git_branch: str = ""
    merge_commit: str = ""
    wbs_summary: str = ""
    architecture_spec: str = ""
    qa_report: str = ""
    pending_diff: str = ""
    error_trace: str = ""
    change_summary: str = ""


class DecisionRequest(BaseModel):
    """HITL approval or rejection decision at the approval gate."""

    action: Literal["approve", "reject"]
    commit_message: Optional[str] = None
