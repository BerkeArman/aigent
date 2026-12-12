from enum import Enum
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class RunStage(str, Enum):
    INIT = "INIT"
    PLANNING = "PLANNING"
    ARCHITECTING = "ARCHITECTING"
    CODING = "CODING"
    QA_VERIFYING = "QA_VERIFYING"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    APPROVED_MERGED = "APPROVED_MERGED"
    REJECTED = "REJECTED"
    HALTED_CIRCUIT_BREAKER = "HALTED_CIRCUIT_BREAKER"


class FrameworkLock(BaseModel):
    """Immutable architectural constraints locked on the first user prompt."""
    model_config = ConfigDict(frozen=True)

    target_framework: Literal["FastAPI", "Next.js", "Spring Boot", "Express"]
    architecture_pattern: Literal["Clean Architecture", "MVC", "Hexagonal", "Modular Monolith"]
    language: str = Field(description="Primary programming language inferred from framework")


class AigentState(BaseModel):
    """Shared deterministic state passed across CrewAI Flow steps."""
    run_id: str = ""
    project_id: str = ""
    user_id: str = ""
    epic_prompt: str = ""

    # Locked on initial prompt
    lock: Optional[FrameworkLock] = None

    # Stage & Circuit Breaker tracking
    stage: RunStage = RunStage.INIT
    retry_count: int = 0
    error_trace: str = ""

    # Artifacts produced by sub-agents (populated in Phase 2)
    wbs_summary: str = ""
    architecture_spec: str = ""
    pending_diff: str = ""
    previous_files_context: str = ""
    submitted_files_map: dict[str, str] = Field(default_factory=dict)
    qa_passed: bool = False
    qa_report: str = ""

    # Project-scoped Git sandbox tracking (populated in Phase 3)
    git_branch: str = ""
    merge_commit: str = ""

