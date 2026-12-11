import subprocess
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.flow.aigent_flow as flow_mod
from app.config import settings
from app.flow import get_project_workspace
from app.main import app
from app.schemas.artifacts import (
    ArchitectureSpec,
    CodeSubmission,
    FileArtifact,
    QAReport,
    WBSOutput,
    WorkOrder,
)
from app.schemas.state import AigentState
from app.security.rbac import rbac_manager
from app.services.run_manager import control_plane


def _git_stdout(workspace: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(workspace),
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def _install_mock_crews(monkeypatch, route_name: str = "status"):
    def fake_wbs(_state: AigentState) -> WBSOutput:
        return WBSOutput(
            epic_summary=f"Add /{route_name} endpoint",
            work_orders=[
                WorkOrder(
                    task_id="TASK-1",
                    title=f"Implement /{route_name}",
                    description=f"Add GET /{route_name} endpoint and pytest coverage",
                )
            ],
        )

    def fake_arch(state: AigentState, _wbs: WBSOutput) -> ArchitectureSpec:
        return ArchitectureSpec(
            enforced_framework=state.lock.target_framework,
            enforced_architecture=state.lock.architecture_pattern,
            db_schema="none",
            api_contracts=f"GET /{route_name} -> 200",
            module_layout=[
                f"src/routers/{route_name}.py",
                "src/main.py",
                f"tests/test_{route_name}.py",
            ],
        )

    def fake_coding(_state: AigentState, _bp: dict[str, str]) -> CodeSubmission:
        return CodeSubmission(
            summary=f"Implemented /{route_name}",
            files=[
                FileArtifact(
                    file_path=f"src/routers/{route_name}.py",
                    content=(
                        "from fastapi import APIRouter\n\n"
                        f"{route_name}_router = APIRouter()\n\n\n"
                        f'@{route_name}_router.get("/{route_name}")\n'
                        f"def get_{route_name}() -> dict[str, str]:\n"
                        f'    return {{"endpoint": "{route_name}"}}\n'
                    ),
                ),
                FileArtifact(
                    file_path="src/main.py",
                    content=(
                        "from fastapi import FastAPI\n"
                        "from src.routers.health import health_router\n"
                        f"from src.routers.{route_name} import {route_name}_router\n\n"
                        'app = FastAPI(title="AIGENT Service")\n'
                        "app.include_router(health_router)\n"
                        f"app.include_router({route_name}_router)\n"
                    ),
                ),
                FileArtifact(
                    file_path=f"tests/test_{route_name}.py",
                    content=(
                        "from fastapi.testclient import TestClient\n"
                        "from src.main import app\n\n"
                        "client = TestClient(app)\n\n\n"
                        f"def test_{route_name}() -> None:\n"
                        f'    resp = client.get("/{route_name}")\n'
                        "    assert resp.status_code == 200\n"
                        f'    assert resp.json() == {{"endpoint": "{route_name}"}}\n'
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
        assert state.project_id != ""
        assert local_passed is True, local_output
        assert len(modified_files) >= 1
        return QAReport(
            passed=True,
            test_summary="All local pytest tests passed.",
            error_trace="",
        )

    monkeypatch.setattr(flow_mod, "run_orchestrator_wbs_crew", fake_wbs)
    monkeypatch.setattr(flow_mod, "run_architect_crew", fake_arch)
    monkeypatch.setattr(flow_mod, "run_coding_crew", fake_coding)
    monkeypatch.setattr(flow_mod, "run_qa_crew", fake_qa)


def _poll_until_stage(
    client: TestClient,
    run_id: str,
    headers: dict[str, str],
    target_stage: str = "AWAITING_APPROVAL",
    timeout_s: float = 15.0,
) -> dict:
    deadline = time.monotonic() + timeout_s
    last_body: dict = {}
    while time.monotonic() < deadline:
        resp = client.get(f"/api/runs/{run_id}", headers=headers)
        assert resp.status_code == 200
        last_body = resp.json()
        if last_body["stage"] == target_stage:
            return last_body
        if last_body["stage"] == "HALTED_CIRCUIT_BREAKER":
            pytest.fail(f"Run unexpectedly halted: {last_body['error_trace']}")
        time.sleep(0.1)
    pytest.fail(
        f"Timed out waiting for stage={target_stage}; last response={last_body}"
    )


@pytest.fixture(autouse=True)
def _isolated_control_plane(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "workspaces_root", str(tmp_path))
    control_plane.reset()
    yield
    control_plane.reset()


def test_api_health():
    client = TestClient(app)
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["ollama_base_url"] == "http://localhost:11434"


def test_project_creation_and_duplicate_rejection():
    client = TestClient(app)
    project_id = "proj-api-create-001"
    owner_headers = {"X-User-Id": "berke"}
    stranger_headers = {"X-User-Id": "stranger"}

    try:
        resp = client.post(
            "/api/projects",
            headers=owner_headers,
            json={
                "project_id": project_id,
                "target_framework": "FastAPI",
                "architecture_pattern": "Clean Architecture",
                "language": "Python",
            },
        )
        assert resp.status_code == 201
        body = resp.json()
        assert body["project_id"] == project_id
        assert body["owner_id"] == "berke"
        assert body["lock"]["target_framework"] == "FastAPI"
        assert body["lock"]["architecture_pattern"] == "Clean Architecture"

        # Duplicate initialization must return 400 Bad Request
        dup = client.post(
            "/api/projects",
            headers=owner_headers,
            json={
                "project_id": project_id,
                "target_framework": "Next.js",
                "architecture_pattern": "MVC",
                "language": "TypeScript",
            },
        )
        assert dup.status_code == 400

        # Owner sees project; unauthorized user does not
        owner_list = client.get("/api/projects", headers=owner_headers)
        assert owner_list.status_code == 200
        assert any(p["project_id"] == project_id for p in owner_list.json())

        stranger_list = client.get("/api/projects", headers=stranger_headers)
        assert stranger_list.status_code == 200
        assert all(p["project_id"] != project_id for p in stranger_list.json())
    finally:
        rbac_manager.revoke_access("berke", project_id)


def test_unauthorized_user_forbidden_on_runs(monkeypatch):
    _install_mock_crews(monkeypatch, route_name="rbaccheck")
    client = TestClient(app)
    project_id = "proj-api-rbac-001"
    owner_headers = {"X-User-Id": "berke"}
    intruder_headers = {"X-User-Id": "intruder"}

    try:
        create_resp = client.post(
            "/api/projects",
            headers=owner_headers,
            json={
                "project_id": project_id,
                "target_framework": "FastAPI",
                "architecture_pattern": "Clean Architecture",
                "language": "Python",
            },
        )
        assert create_resp.status_code == 201

        # Missing X-User-Id header -> 403
        no_hdr = client.post(
            "/api/runs",
            json={"project_id": project_id, "epic_prompt": "No header"},
        )
        assert no_hdr.status_code == 403

        # Unauthorized user on POST /api/runs -> 403
        unauth_run = client.post(
            "/api/runs",
            headers=intruder_headers,
            json={"project_id": project_id, "epic_prompt": "Unauthorized run"},
        )
        assert unauth_run.status_code == 403

        # Start authorized run, then verify unauthorized user gets 403 on GET /api/runs/{run_id}
        start_resp = client.post(
            "/api/runs",
            headers=owner_headers,
            json={"project_id": project_id, "epic_prompt": "Add rbaccheck endpoint"},
        )
        assert start_resp.status_code == 202
        run_id = start_resp.json()["run_id"]

        _poll_until_stage(client, run_id, owner_headers, "AWAITING_APPROVAL")

        unauth_poll = client.get(f"/api/runs/{run_id}", headers=intruder_headers)
        assert unauth_poll.status_code == 403

        unauth_decide = client.post(
            f"/api/runs/{run_id}/decision",
            headers=intruder_headers,
            json={"action": "approve"},
        )
        assert unauth_decide.status_code == 403
    finally:
        rbac_manager.revoke_access("berke", project_id)


def test_run_lifecycle_approve_and_reject(monkeypatch):
    _install_mock_crews(monkeypatch, route_name="status")
    client = TestClient(app)
    project_id = "proj-api-lifecycle-001"
    owner_headers = {"X-User-Id": "berke"}

    try:
        # 1. Create project
        proj = client.post(
            "/api/projects",
            headers=owner_headers,
            json={
                "project_id": project_id,
                "target_framework": "FastAPI",
                "architecture_pattern": "Clean Architecture",
                "language": "Python",
            },
        )
        assert proj.status_code == 201
        workspace = get_project_workspace(project_id)

        # 2. Run #1 -> Approve & Merge
        run1 = client.post(
            "/api/runs",
            headers=owner_headers,
            json={"project_id": project_id, "epic_prompt": "Build status endpoint"},
        )
        assert run1.status_code == 202
        run1_id = run1.json()["run_id"]

        paused1 = _poll_until_stage(client, run1_id, owner_headers, "AWAITING_APPROVAL")
        assert paused1["qa_passed"] is True
        assert "diff --git" in paused1["pending_diff"]
        assert "src/routers/status.py" in paused1["pending_diff"]
        assert "AWAITING_APPROVAL" in paused1["change_summary"]

        approved = client.post(
            f"/api/runs/{run1_id}/decision",
            headers=owner_headers,
            json={"action": "approve", "commit_message": "feat: merge status endpoint"},
        )
        assert approved.status_code == 200
        approved_body = approved.json()
        assert approved_body["stage"] == "APPROVED_MERGED"
        assert len(approved_body["merge_commit"]) == 40
        assert approved_body["pending_diff"] == ""
        assert approved_body["change_summary"] == ""

        main_sha_after_approve = _git_stdout(workspace, "rev-parse", "main")
        assert main_sha_after_approve == approved_body["merge_commit"]

        # 3. Run #2 -> Reject & Rollback (main stays completely unmodified)
        _install_mock_crews(monkeypatch, route_name="beta")
        run2 = client.post(
            "/api/runs",
            headers=owner_headers,
            json={"project_id": project_id, "epic_prompt": "Build beta endpoint"},
        )
        assert run2.status_code == 202
        run2_id = run2.json()["run_id"]

        paused2 = _poll_until_stage(client, run2_id, owner_headers, "AWAITING_APPROVAL")
        assert "src/routers/beta.py" in paused2["pending_diff"]

        rejected = client.post(
            f"/api/runs/{run2_id}/decision",
            headers=owner_headers,
            json={"action": "reject"},
        )
        assert rejected.status_code == 200
        rejected_body = rejected.json()
        assert rejected_body["stage"] == "REJECTED"
        assert rejected_body["pending_diff"] == ""
        assert _git_stdout(workspace, "rev-parse", "main") == main_sha_after_approve
        assert not (workspace / "src/routers/beta.py").exists()
    finally:
        rbac_manager.revoke_access("berke", project_id)
