import shutil
import pytest
from pydantic import ValidationError

import app.flow.aigent_flow as flow_mod
from app.boilerplates import get_boilerplate
from app.config import settings
from app.flow import AigentFlow, get_project_workspace
from app.schemas.artifacts import (
    ArchitectureSpec,
    CodeSubmission,
    FileArtifact,
    QAReport,
    WBSOutput,
    WorkOrder,
)
from app.schemas.state import AigentState, FrameworkLock, RunStage


def test_boilerplates_and_sandbox_isolation():
    lock = FrameworkLock(
        target_framework="FastAPI",
        architecture_pattern="Clean Architecture",
        language="Python",
    )
    with pytest.raises(ValidationError):
        lock.architecture_pattern = "MVC"  # type: ignore[misc]

    fastapi_bp = get_boilerplate(lock)
    for expected_path in (
        "src/__init__.py",
        "src/domain/__init__.py",
        "src/services/__init__.py",
        "src/routers/__init__.py",
        "src/routers/health.py",
        "src/main.py",
        "tests/__init__.py",
        "tests/test_health.py",
    ):
        assert expected_path in fastapi_bp

    for fw in ("Next.js", "Spring Boot", "Express"):
        bp = get_boilerplate(fw, "Hexagonal")
        assert len(bp) >= 1

    with pytest.raises(ValueError):
        get_project_workspace("../escape")


def test_circuit_breaker_halts_at_max_retries(monkeypatch, tmp_path):
    """Verify retry < 3 rule: 3 consecutive QA failures trip HALTED_CIRCUIT_BREAKER."""
    monkeypatch.setattr(settings, "workspaces_root", str(tmp_path))

    coding_attempts = 0

    def fake_wbs(_state: AigentState) -> WBSOutput:
        return WBSOutput(
            epic_summary="Broken epic simulation",
            work_orders=[
                WorkOrder(
                    task_id="TASK-1",
                    title="Broken endpoint",
                    description="Intentional broken test for circuit breaker check",
                )
            ],
        )

    def fake_arch(state: AigentState, _wbs: WBSOutput) -> ArchitectureSpec:
        return ArchitectureSpec(
            enforced_framework=state.lock.target_framework,
            enforced_architecture=state.lock.architecture_pattern,
            db_schema="dict",
            api_contracts="GET /broken",
            module_layout=["src/main.py", "tests/test_broken.py"],
        )

    def fake_coding(_state: AigentState, _bp: dict[str, str]) -> CodeSubmission:
        nonlocal coding_attempts
        coding_attempts += 1
        return CodeSubmission(
            summary=f"Attempt {coding_attempts}",
            files=[
                FileArtifact(
                    file_path="tests/test_broken.py",
                    content="def test_always_fails():\n    assert 1 == 2\n",
                )
            ],
        )

    def fake_qa(
        state: AigentState,
        local_passed: bool,
        local_output: str,
        modified_files: list[str],
    ) -> QAReport:
        assert state.project_id == "proj-cb-test"
        assert local_passed is False
        assert "tests/test_broken.py" in modified_files
        return QAReport(
            passed=False,
            test_summary="Failing test suite",
            error_trace=local_output,
        )

    monkeypatch.setattr(flow_mod, "run_orchestrator_wbs_crew", fake_wbs)
    monkeypatch.setattr(flow_mod, "run_architect_crew", fake_arch)
    monkeypatch.setattr(flow_mod, "run_coding_crew", fake_coding)
    monkeypatch.setattr(flow_mod, "run_qa_crew", fake_qa)

    lock = FrameworkLock(
        target_framework="FastAPI",
        architecture_pattern="Clean Architecture",
        language="Python",
    )
    flow = AigentFlow()
    flow.kickoff(
        inputs={
            "run_id": "run-cb-001",
            "project_id": "proj-cb-test",
            "user_id": "berke",
            "epic_prompt": "Test circuit breaker halt",
            "lock": lock,
        }
    )

    assert coding_attempts == 3
    assert flow.state.retry_count == 3
    assert flow.state.qa_passed is False
    assert flow.state.stage == RunStage.HALTED_CIRCUIT_BREAKER


def test_phase2_end_to_end_local_ollama_flow():
    """Live end-to-end Phase 2 execution using 100% local Ollama (qwen2.5:7b & qwen2.5-coder:7b)."""
    project_id = "proj-phase2-tasks"
    workspace = get_project_workspace(project_id)
    if workspace.exists():
        shutil.rmtree(workspace)

    lock = FrameworkLock(
        target_framework="FastAPI",
        architecture_pattern="Clean Architecture",
        language="Python",
    )

    flow = AigentFlow()
    summary = flow.kickoff(
        inputs={
            "run_id": "run-phase2-001",
            "project_id": project_id,
            "user_id": "berke",
            "epic_prompt": (
                "Build an in-memory Task Tracker service with POST /tasks "
                "(accepting title and completed=False) and GET /tasks returning "
                "the list of created tasks."
            ),
            "lock": lock,
        }
    )

    print(f"\nFINAL STAGE: {flow.state.stage.value}")
    print(f"RETRIES USED: {flow.state.retry_count}")

    # Verify immutable FrameworkLock & 0% architectural drift
    assert flow.state.lock == lock
    wbs = WBSOutput.model_validate_json(flow.state.wbs_summary)
    assert len(wbs.work_orders) >= 1

    arch = ArchitectureSpec.model_validate_json(flow.state.architecture_spec)
    assert arch.enforced_framework == "FastAPI"
    assert arch.enforced_architecture == "Clean Architecture"

    # Verify sandboxed workspace artifacts and HITL pause gate
    assert workspace.exists()
    assert flow.state.pending_diff != ""
    assert flow.state.retry_count < settings.max_qa_retries
    assert flow.state.qa_passed is True
    assert flow.state.stage == RunStage.AWAITING_APPROVAL
    assert "AWAITING_APPROVAL" in str(summary)
