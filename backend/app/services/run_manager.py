from __future__ import annotations

import threading
import uuid
from pathlib import Path
from typing import Literal

from app.flow.aigent_flow import (
    AigentFlow,
    get_project_workspace,
    get_workspaces_root,
)
from app.schemas.api import (
    ProjectCreateRequest,
    ProjectResponse,
    RunStatusResponse,
)
from app.schemas.state import FrameworkLock, RunStage
from app.security.rbac import AccessDeniedError, rbac_manager
from app.tools.git_ops import WorkspaceGitManager

_PROJECT_META_FILENAME = ".aigent_project.json"


class AigentControlPlane:
    """Thread-safe Project & AigentFlow Run Lifecycle Manager."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._projects: dict[str, ProjectResponse] = {}
        self._runs: dict[str, AigentFlow] = {}
        self._threads: dict[str, threading.Thread] = {}
        self._git_manager = WorkspaceGitManager()

    @staticmethod
    def _meta_path(workspace: Path) -> Path:
        return workspace / _PROJECT_META_FILENAME

    @staticmethod
    def _build_status(flow: AigentFlow) -> RunStatusResponse:
        state = flow.state
        if state.lock is None:
            raise RuntimeError(f"Run '{state.run_id}' is missing its FrameworkLock.")
        return RunStatusResponse(
            run_id=state.run_id,
            project_id=state.project_id,
            user_id=state.user_id,
            stage=state.stage,
            lock=state.lock,
            retry_count=state.retry_count,
            qa_passed=state.qa_passed,
            git_branch=state.git_branch,
            merge_commit=state.merge_commit,
            wbs_summary=state.wbs_summary,
            architecture_spec=state.architecture_spec,
            qa_report=state.qa_report,
            pending_diff=state.pending_diff,
            error_trace=state.error_trace,
            change_summary=flow.change_summary
            if state.stage == RunStage.AWAITING_APPROVAL
            else "",
        )

    def _load_project(self, project_id: str) -> ProjectResponse:
        with self._lock:
            cached = self._projects.get(project_id)
            if cached is not None:
                return cached

        workspace = get_project_workspace(project_id)
        meta_path = self._meta_path(workspace)
        if not meta_path.exists():
            raise KeyError(f"Project '{project_id}' not found.")

        project = ProjectResponse.model_validate_json(
            meta_path.read_text(encoding="utf-8")
        )
        if rbac_manager.get_role(project.owner_id, project.project_id) is None:
            try:
                rbac_manager.register_project_owner(
                    project.owner_id, project.project_id
                )
            except AccessDeniedError:
                pass
        with self._lock:
            self._projects[project_id] = project
        return project

    def create_project(
        self, user_id: str, req: ProjectCreateRequest
    ) -> ProjectResponse:
        """Initialize a new sandboxed project with an immutable FrameworkLock and Git baseline."""
        uid = user_id.strip() if isinstance(user_id, str) else ""
        if not uid:
            raise AccessDeniedError("Missing X-User-Id header for project creation.")

        workspace = get_project_workspace(req.project_id)
        meta_path = self._meta_path(workspace)

        with self._lock:
            if req.project_id in self._projects or meta_path.exists():
                raise ValueError(
                    f"Project '{req.project_id}' already exists and cannot be re-initialized."
                )

            rbac_manager.register_project_owner(uid, req.project_id)
            self._git_manager.ensure_repo(workspace)

            lock = FrameworkLock(
                target_framework=req.target_framework,
                architecture_pattern=req.architecture_pattern,
                language=req.language,
            )
            project = ProjectResponse(
                project_id=req.project_id,
                lock=lock,
                owner_id=uid,
            )
            meta_path.write_text(project.model_dump_json(indent=2), encoding="utf-8")
            self._projects[req.project_id] = project
            return project

    def list_projects(self, user_id: str) -> list[ProjectResponse]:
        """Return only projects for which user_id passes RBAC 'read' authorization."""
        uid = user_id.strip() if isinstance(user_id, str) else ""
        if not uid:
            raise AccessDeniedError("Missing X-User-Id header.")

        discovered: dict[str, ProjectResponse] = {}
        with self._lock:
            discovered.update(self._projects)

        root = get_workspaces_root()
        if root.exists():
            for child in sorted(root.iterdir()):
                if not child.is_dir():
                    continue
                meta_path = self._meta_path(child)
                if meta_path.exists() and child.name not in discovered:
                    try:
                        project = ProjectResponse.model_validate_json(
                            meta_path.read_text(encoding="utf-8")
                        )
                        if (
                            rbac_manager.get_role(
                                project.owner_id, project.project_id
                            )
                            is None
                        ):
                            try:
                                rbac_manager.register_project_owner(
                                    project.owner_id, project.project_id
                                )
                            except AccessDeniedError:
                                pass
                        discovered[project.project_id] = project
                    except Exception:
                        continue

        authorized: list[ProjectResponse] = []
        for pid in sorted(discovered):
            try:
                rbac_manager.authorize(uid, pid, "read")
                authorized.append(discovered[pid])
            except AccessDeniedError:
                continue
        return authorized

    def start_run(
        self, user_id: str, project_id: str, epic_prompt: str
    ) -> RunStatusResponse:
        """Authorize 'execute', initialize AigentFlow, and dispatch execution on a daemon thread."""
        uid = user_id.strip() if isinstance(user_id, str) else ""
        if not uid:
            raise AccessDeniedError("Missing X-User-Id header.")

        # Hydrate project metadata & owner RBAC from .aigent_project.json (survives uvicorn --reload)
        project = self._load_project(project_id)

        # Strictly verify RBAC before spawning any thread or running any LLM
        rbac_manager.authorize(uid, project_id, "execute")
        run_id = f"run-{uuid.uuid4().hex[:8]}"

        flow = AigentFlow()
        flow.state.run_id = run_id
        flow.state.project_id = project.project_id
        flow.state.user_id = user_id.strip()
        flow.state.epic_prompt = epic_prompt
        flow.state.lock = project.lock
        flow.state.stage = RunStage.INIT

        def _execute_flow() -> None:
            try:
                flow.kickoff()
            except Exception as exc:  # pragma: no cover - defensive thread guard
                flow.state.error_trace = f"{type(exc).__name__}: {exc}"

        thread = threading.Thread(
            target=_execute_flow,
            name=f"aigent-{run_id}",
            daemon=True,
        )

        with self._lock:
            self._runs[run_id] = flow
            self._threads[run_id] = thread
            initial_status = self._build_status(flow)

        thread.start()
        return initial_status

    def get_run(self, user_id: str, run_id: str) -> RunStatusResponse:
        """Enforce RBAC 'read' and return the live RunStatusResponse for run_id."""
        with self._lock:
            flow = self._runs.get(run_id)
        if flow is None:
            raise KeyError(f"Run '{run_id}' not found.")

        rbac_manager.authorize(user_id, flow.state.project_id, "read")
        return self._build_status(flow)

    def decide_run(
        self,
        user_id: str,
        run_id: str,
        action: Literal["approve", "reject"],
        commit_message: str | None = None,
    ) -> RunStatusResponse:
        """Enforce RBAC 'approve' and execute HITL approve_and_merge or reject_and_rollback."""
        with self._lock:
            flow = self._runs.get(run_id)
        if flow is None:
            raise KeyError(f"Run '{run_id}' not found.")

        rbac_manager.authorize(user_id, flow.state.project_id, "approve")

        if action == "approve":
            flow.approve_and_merge(
                commit_message=commit_message, approver_id=user_id
            )
        elif action == "reject":
            flow.reject_and_rollback(approver_id=user_id)
        else:
            raise ValueError(f"Unsupported HITL decision action: {action!r}")

        return self._build_status(flow)

    def reset(self) -> None:
        """Clear in-memory caches (primarily for isolated test runs)."""
        with self._lock:
            self._projects.clear()
            self._runs.clear()
            self._threads.clear()


control_plane = AigentControlPlane()
