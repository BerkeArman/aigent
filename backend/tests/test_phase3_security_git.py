import subprocess
from pathlib import Path

import pytest

import app.flow.aigent_flow as flow_mod
from app.boilerplates import get_boilerplate
from app.config import settings
from app.flow import AigentFlow, get_project_workspace
from app.flow.aigent_flow import run_local_workspace_checks
from app.schemas.artifacts import (
    ArchitectureSpec,
    CodeSubmission,
    FileArtifact,
    QAReport,
    WBSOutput,
    WorkOrder,
)
from app.schemas.state import AigentState, FrameworkLock, RunStage
from app.security import (
    AccessDeniedError,
    ProjectRBAC,
    Role,
    rbac_manager,
    register_project_owner,
)


def _git_stdout(workspace: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(workspace),
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def _install_passing_mock_crews(monkeypatch):
    """Monkeypatch the 4 crew runners so AigentFlow executes deterministically in <1s."""

    def fake_wbs(_state: AigentState) -> WBSOutput:
        return WBSOutput(
            epic_summary="Add ping endpoint",
            work_orders=[
                WorkOrder(
                    task_id="TASK-1",
                    title="Implement ping router",
                    description="Add GET /ping returning pong",
                )
            ],
        )

    def fake_arch(state: AigentState, _wbs: WBSOutput) -> ArchitectureSpec:
        return ArchitectureSpec(
            enforced_framework=state.lock.target_framework,
            enforced_architecture=state.lock.architecture_pattern,
            db_schema="none",
            api_contracts="GET /ping -> 200 {'ping': 'pong'}",
            module_layout=["src/routers/ping.py", "src/main.py", "tests/test_ping.py"],
        )

    def fake_coding(_state: AigentState, _bp: dict[str, str]) -> CodeSubmission:
        return CodeSubmission(
            summary="Implemented /ping endpoint and unit test",
            files=[
                FileArtifact(
                    file_path="src/routers/ping.py",
                    content=(
                        "from fastapi import APIRouter\n\n"
                        "ping_router = APIRouter()\n\n\n"
                        '@ping_router.get("/ping")\n'
                        "def ping() -> dict[str, str]:\n"
                        '    return {"ping": "pong"}\n'
                    ),
                ),
                FileArtifact(
                    file_path="src/main.py",
                    content=(
                        "from fastapi import FastAPI\n"
                        "from src.routers.health import health_router\n"
                        "from src.routers.ping import ping_router\n\n"
                        'app = FastAPI(title="AIGENT Service")\n'
                        "app.include_router(health_router)\n"
                        "app.include_router(ping_router)\n"
                    ),
                ),
                FileArtifact(
                    file_path="tests/test_ping.py",
                    content=(
                        "from fastapi.testclient import TestClient\n"
                        "from src.main import app\n\n"
                        "client = TestClient(app)\n\n\n"
                        "def test_ping() -> None:\n"
                        '    resp = client.get("/ping")\n'
                        "    assert resp.status_code == 200\n"
                        '    assert resp.json() == {"ping": "pong"}\n'
                    ),
                ),
            ],
        )

    def fake_qa(
        state: AigentState,
        local_passed: bool,
        local_output: str,
        modified_files: list[str],
    ) -> QAReport:
        assert local_passed is True, local_output
        assert "src/routers/ping.py" in modified_files
        return QAReport(
            passed=True,
            test_summary="All local pytest suites passed.",
            error_trace="",
        )

    monkeypatch.setattr(flow_mod, "run_orchestrator_wbs_crew", fake_wbs)
    monkeypatch.setattr(flow_mod, "run_architect_crew", fake_arch)
    monkeypatch.setattr(flow_mod, "run_coding_crew", fake_coding)
    monkeypatch.setattr(flow_mod, "run_qa_crew", fake_qa)


def test_unauthorized_user_blocked_before_llm_or_disk(monkeypatch, tmp_path):
    """Unauthorized user_id raises AccessDeniedError before any LLM call or workspace creation."""
    monkeypatch.setattr(settings, "workspaces_root", str(tmp_path))

    llm_called = False

    def fail_if_called(*_args, **_kwargs):
        nonlocal llm_called
        llm_called = True
        raise AssertionError("LLM crew should never be invoked for unauthorized user")

    monkeypatch.setattr(flow_mod, "run_orchestrator_wbs_crew", fail_if_called)

    lock = FrameworkLock(
        target_framework="FastAPI",
        architecture_pattern="Clean Architecture",
        language="Python",
    )
    flow = AigentFlow()
    with pytest.raises(AccessDeniedError):
        flow.kickoff(
            inputs={
                "run_id": "run-unauth-001",
                "project_id": "proj-alpha",
                "user_id": "intruder",
                "epic_prompt": "Exfiltrate project data",
                "lock": lock,
            }
        )

    assert llm_called is False
    assert not (tmp_path / "proj-alpha").exists()


def test_rbac_role_permissions_and_project_owner():
    """Verify VIEWER, ENGINEER, ADMIN permissions, owner registration, and revocation."""
    rbac = ProjectRBAC(seed_defaults=False)

    rbac.register_project_owner("alice", "proj-new")
    assert rbac.authorize("alice", "proj-new", "read") == Role.ADMIN
    assert rbac.authorize("alice", "proj-new", "execute") == Role.ADMIN
    assert rbac.authorize("alice", "proj-new", "approve") == Role.ADMIN

    # Another user cannot hijack ownership of an already-registered project
    with pytest.raises(AccessDeniedError):
        rbac.register_project_owner("mallory", "proj-new")

    # ENGINEER: read + execute, but cannot approve
    rbac.grant_access("bob", "proj-new", Role.ENGINEER)
    assert rbac.authorize("bob", "proj-new", "read") == Role.ENGINEER
    assert rbac.authorize("bob", "proj-new", "execute") == Role.ENGINEER
    with pytest.raises(AccessDeniedError):
        rbac.authorize("bob", "proj-new", "approve")

    # VIEWER: read only, cannot execute or approve
    rbac.grant_access("carol", "proj-new", Role.VIEWER)
    assert rbac.authorize("carol", "proj-new", "read") == Role.VIEWER
    with pytest.raises(AccessDeniedError):
        rbac.authorize("carol", "proj-new", "execute")
    with pytest.raises(AccessDeniedError):
        rbac.authorize("carol", "proj-new", "approve")

    # Revoking access blocks all actions
    rbac.revoke_access("carol", "proj-new")
    with pytest.raises(AccessDeniedError):
        rbac.authorize("carol", "proj-new", "read")


def test_git_sandbox_approve_and_merge_lifecycle(monkeypatch, tmp_path):
    """Changes stay isolated on aigent/<run_id> at AWAITING_APPROVAL and merge to main on approve."""
    monkeypatch.setattr(settings, "workspaces_root", str(tmp_path))
    _install_passing_mock_crews(monkeypatch)

    project_id = "proj-git-merge-test"
    register_project_owner("berke", project_id)
    rbac_manager.grant_access("dev-eng", project_id, Role.ENGINEER)

    lock = FrameworkLock(
        target_framework="FastAPI",
        architecture_pattern="Clean Architecture",
        language="Python",
    )

    try:
        flow = AigentFlow()
        flow.kickoff(
            inputs={
                "run_id": "run-merge-001",
                "project_id": project_id,
                "user_id": "berke",
                "epic_prompt": "Add ping endpoint",
                "lock": lock,
            }
        )

        workspace = get_project_workspace(project_id)
        assert flow.state.stage == RunStage.AWAITING_APPROVAL
        assert flow.state.qa_passed is True
        assert flow.state.git_branch == "aigent/run-merge-001"
        assert "diff --git" in flow.state.pending_diff
        assert "src/routers/ping.py" in flow.state.pending_diff

        # Confirm we are on the feature branch and `main` does NOT contain ping.py yet
        assert _git_stdout(workspace, "rev-parse", "--abbrev-ref", "HEAD") == "aigent/run-merge-001"
        main_tree = _git_stdout(workspace, "ls-tree", "-r", "--name-only", "main")
        assert "src/routers/ping.py" not in main_tree

        # ENGINEER cannot approve/merge
        flow.state.user_id = "dev-eng"
        with pytest.raises(AccessDeniedError):
            flow.approve_and_merge()

        # ADMIN approves and merges
        flow.state.user_id = "berke"
        merged_state = flow.approve_and_merge()
        assert merged_state.stage == RunStage.APPROVED_MERGED
        assert len(merged_state.merge_commit) == 40
        assert merged_state.pending_diff == ""
        assert merged_state.error_trace == ""

        # Verify `main` now has the merged file and feature branch was deleted
        assert _git_stdout(workspace, "rev-parse", "--abbrev-ref", "HEAD") == "main"
        assert _git_stdout(workspace, "rev-parse", "HEAD") == merged_state.merge_commit
        main_tree_after = _git_stdout(workspace, "ls-tree", "-r", "--name-only", "main")
        assert "src/routers/ping.py" in main_tree_after
        branches = _git_stdout(workspace, "branch", "--list", "aigent/run-merge-001")
        assert branches == ""
    finally:
        rbac_manager.revoke_access("berke", project_id)
        rbac_manager.revoke_access("dev-eng", project_id)


def test_git_sandbox_reject_and_rollback_lifecycle(monkeypatch, tmp_path):
    """reject_and_rollback() discards aigent/<run_id>, leaves main untouched, and wipes sprint state."""
    monkeypatch.setattr(settings, "workspaces_root", str(tmp_path))
    _install_passing_mock_crews(monkeypatch)

    project_id = "proj-git-reject-test"
    register_project_owner("berke", project_id)

    lock = FrameworkLock(
        target_framework="FastAPI",
        architecture_pattern="Clean Architecture",
        language="Python",
    )

    try:
        flow = AigentFlow()
        flow.kickoff(
            inputs={
                "run_id": "run-reject-001",
                "project_id": project_id,
                "user_id": "berke",
                "epic_prompt": "Add ping endpoint to reject",
                "lock": lock,
            }
        )

        workspace = get_project_workspace(project_id)
        assert flow.state.stage == RunStage.AWAITING_APPROVAL
        main_sha_before = _git_stdout(workspace, "rev-parse", "main")

        rejected_state = flow.reject_and_rollback()
        assert rejected_state.stage == RunStage.REJECTED
        assert rejected_state.pending_diff == ""
        assert rejected_state.error_trace == ""

        # Verify back on untouched `main`, feature branch deleted, rejected file gone
        assert _git_stdout(workspace, "rev-parse", "--abbrev-ref", "HEAD") == "main"
        assert _git_stdout(workspace, "rev-parse", "main") == main_sha_before
        assert not (workspace / "src/routers/ping.py").exists()
        branches = _git_stdout(workspace, "branch", "--list", "aigent/run-reject-001")
        assert branches == ""
    finally:
        rbac_manager.revoke_access("berke", project_id)


def test_nextjs_missing_public_image_asset_fails_qa(tmp_path):
    """Missing local image referenced in TSX fails QA with actionable public/ guidance."""
    lock = FrameworkLock(
        target_framework="Next.js",
        architecture_pattern="Modular Monolith",
        language="TypeScript",
    )
    bp = get_boilerplate(lock)

    ws = tmp_path / "proj-nextjs-assets"
    ws.mkdir()
    for rel, content in bp.items():
        target = ws / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    (ws / "src/components/Card.tsx").write_text(
        "export default function Card() {\n"
        '  return <div><img src="/missing.jpg" alt="Missing" /></div>;\n'
        "}\n",
        encoding="utf-8",
    )
    (ws / "src/app/page.tsx").write_text(
        'import Card from "@/components/Card";\n'
        "export default function HomePage() {\n"
        "  return <main><Card /></main>;\n"
        "}\n",
        encoding="utf-8",
    )

    passed, output = run_local_workspace_checks(
        ws, lock, ["src/components/Card.tsx", "src/app/page.tsx"]
    )
    assert passed is False
    assert "/missing.jpg" in output
    assert "public/" in output

    # Replacing missing <img> with Tailwind gradient placeholder passes QA
    (ws / "src/components/Card.tsx").write_text(
        "export default function Card() {\n"
        '  return <div className="h-40 rounded-lg bg-gradient-to-br from-indigo-500 to-purple-600" />;\n'
        "}\n",
        encoding="utf-8",
    )
    passed, output = run_local_workspace_checks(
        ws, lock, ["src/components/Card.tsx", "src/app/page.tsx"]
    )
    assert passed is True, output
