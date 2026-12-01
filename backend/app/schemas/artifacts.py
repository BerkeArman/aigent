from pydantic import BaseModel, Field


class WorkOrder(BaseModel):
    """Single actionable work item decomposed from an Epic by the Orchestrator."""

    task_id: str = Field(description="Unique task identifier, e.g. TASK-1")
    title: str = Field(description="Short title of the work order")
    description: str = Field(description="Detailed implementation instructions")
    assigned_role: str = Field(
        default="Coding Squad",
        description="Logical agent squad responsible for implementing this work order",
    )


class WBSOutput(BaseModel):
    """Work Breakdown Structure produced by the Orchestrator Agent."""

    epic_summary: str = Field(description="Concise summary of the decomposed Epic")
    work_orders: list[WorkOrder] = Field(
        default_factory=list,
        description="Ordered list of work orders for downstream execution",
    )


class ArchitectureSpec(BaseModel):
    """System design and API/DB contract produced by the Architect Agent (0% drift)."""

    enforced_framework: str = Field(description="Locked target framework name")
    enforced_architecture: str = Field(description="Locked architecture pattern")
    db_schema: str = Field(description="Database or in-memory domain model schema")
    api_contracts: str = Field(description="API routes, request/response contracts")
    module_layout: list[str] = Field(
        default_factory=list,
        description="Relative file paths matching the locked architecture pattern",
    )


class FileArtifact(BaseModel):
    """Single generated or modified file inside the project workspace."""

    file_path: str = Field(
        description="Relative path inside workspaces/<project_id>/, e.g. src/main.py"
    )
    content: str = Field(description="Complete source code content of the file")


class CodeSubmission(BaseModel):
    """Modular code and unit test bundle produced by the Coding Squad Agent."""

    summary: str = Field(description="Summary of implemented modules and unit tests")
    files: list[FileArtifact] = Field(
        default_factory=list,
        description="Complete set of generated/modified source and test files",
    )


class QAReport(BaseModel):
    """Structured QA verification report produced by the QA & Review Agent."""

    passed: bool = Field(
        description="True only when all local pytest suites and static checks pass"
    )
    test_summary: str = Field(description="Summary of pytest execution and review")
    error_trace: str = Field(
        default="",
        description="Failure stack trace and actionable remediation guidance if passed is False",
    )
