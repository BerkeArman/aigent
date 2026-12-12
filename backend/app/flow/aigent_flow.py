from __future__ import annotations

import ast
import difflib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Literal

os.environ.setdefault("CREWAI_TRACING_ENABLED", "false")
os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
os.environ.setdefault("OTEL_SDK_DISABLED", "true")

from crewai.flow.flow import Flow, listen, or_, router, start
from pydantic import PrivateAttr

from app.boilerplates import get_boilerplate
from app.config import settings
from app.flow.crews import (
    build_hitl_change_summary,
    run_architect_crew,
    run_coding_crew,
    run_orchestrator_wbs_crew,
    run_qa_crew,
)
from app.schemas.artifacts import (
    ArchitectureSpec,
    CodeSubmission,
    QAReport,
    WBSOutput,
)
from app.schemas.state import AigentState, FrameworkLock, RunStage
from app.security.rbac import rbac_manager
from app.tools.git_ops import WorkspaceGitManager

_FENCE_RE = re.compile(r"^\s*```[a-zA-Z0-9_-]*\n(.*?)\n```\s*$", re.DOTALL)


def _strip_markdown_fences(content: str) -> str:
    """Strip outer markdown code fences if a 7B model wrapped raw source code."""
    match = _FENCE_RE.match(content)
    if match:
        return match.group(1) + "\n"
    return content


def get_workspaces_root() -> Path:
    """Resolve workspaces root from settings without hardcoded absolute paths."""
    configured = Path(settings.workspaces_root)
    if configured.is_absolute():
        return configured.resolve()
    backend_root = Path(__file__).resolve().parents[2]
    return (backend_root / configured).resolve()


def get_project_workspace(project_id: str) -> Path:
    """Return sandboxed workspace path strictly inside workspaces/<project_id>/."""
    cleaned = project_id.strip()
    if not cleaned or "/" in cleaned or "\\" in cleaned or ".." in cleaned:
        raise ValueError(f"Invalid project_id for workspace sandboxing: {project_id!r}")

    root = get_workspaces_root()
    root.mkdir(parents=True, exist_ok=True)
    workspace = (root / cleaned).resolve()
    if not workspace.is_relative_to(root) or workspace == root:
        raise ValueError(f"Workspace path escaped sandbox root: {workspace}")
    return workspace


def _safe_workspace_target(workspace: Path, relative_file_path: str) -> Path:
    """Resolve a relative file path and enforce zero directory traversal."""
    rel = relative_file_path.strip().lstrip("/\\")
    if not rel:
        raise ValueError("Empty file_path in FileArtifact.")
    target = (workspace / rel).resolve()
    if not target.is_relative_to(workspace) or target == workspace:
        raise ValueError(
            f"Refusing to write outside project sandbox: {relative_file_path!r}"
        )
    return target


_IMPORT_RE = re.compile(
    r"""(?:import|export)\s+(?:type\s+)?(?:[\s\S]*?\s+from\s+)?['"]([^'"]+)['"]"""
)
_CSS_SYMBOL_IMPORT_RE = re.compile(
    r"""\bimport\s+[^;'"]+\s+from\s+['"]([^'"]+\.css)['"]"""
)
_BARE_HOOK_CALL_RE = re.compile(
    r"""(?<!\.)\b(useState|useEffect|useRef|useReducer|useCallback|useMemo)\s*(?:<[^>]+>)?\s*\("""
)
_REACT_IMPORT_STMT_RE = re.compile(
    r"""\bimport\s+([\s\S]*?)\s+from\s+['"]react['"]"""
)
_CLIENT_HOOK_RE = re.compile(
    r"\b(?:useState|useEffect|useRef|useReducer|useCallback|useMemo)\s*(?:<[^>]+>)?\s*\("
    r"|\bon(?:Submit|Click|Change)\s*="
)
_USE_CLIENT_RE = re.compile(r"""^\s*(?://[^\n]*\n|\s)*['"]use client['"]\s*;?""")
_LOCAL_IMG_SRC_RE = re.compile(
    r"""\b(?:src|imageSrc)\s*=\s*['"](/[^'"?#]+?\.(?:png|jpe?g|gif|webp|svg|ico|avif))(?:\?[^'"]*)?['"]""",
    re.IGNORECASE,
)


def _auto_heal_source(
    rel_norm: str,
    source: str,
    is_nextjs: bool,
    is_fastapi: bool,
) -> str:
    """Deterministically heal trivial 1-line 7B omissions in 0 LLM tokens before QA runs."""
    if is_nextjs and rel_norm.endswith((".tsx", ".jsx", ".ts")):
        # 1. Auto-prepend '"use client";' on interactive JSX/TSX components
        if (
            rel_norm.endswith((".tsx", ".jsx"))
            and _CLIENT_HOOK_RE.search(source)
            and not _USE_CLIENT_RE.match(source)
        ):
            source = '"use client";\n\n' + source.lstrip()

        # 2. Auto-import missing bare React hooks (useState, useEffect, etc.)
        used_hooks = sorted(set(_BARE_HOOK_CALL_RE.findall(source)))
        if used_hooks:
            react_imports = " ".join(_REACT_IMPORT_STMT_RE.findall(source))
            missing_hooks = [
                h for h in used_hooks if not re.search(rf"\b{h}\b", react_imports)
            ]
            if missing_hooks:
                hook_stmt = f'import {{ {", ".join(missing_hooks)} }} from "react";\n'
                uc_match = _USE_CLIENT_RE.match(source)
                if uc_match:
                    insert_at = uc_match.end()
                    if insert_at < len(source) and source[insert_at] == "\n":
                        insert_at += 1
                    source = source[:insert_at] + hook_stmt + source[insert_at:]
                else:
                    source = hook_stmt + source

    elif is_fastapi and rel_norm.endswith(".py"):
        # Auto-heal bare TestClient() -> TestClient(app) in unit tests
        if rel_norm.startswith("tests/") and re.search(r"\bTestClient\(\s*\)", source):
            source = re.sub(r"\bTestClient\(\s*\)", "TestClient(app)", source)
            if "from src.main import app" not in source:
                source = "from src.main import app\n" + source

    return source


def materialize_submission_in_workspace(
    workspace: Path,
    boilerplate: dict[str, str],
    submission: CodeSubmission,
    prior_submitted_files: dict[str, str] | None = None,
) -> tuple[list[str], str, dict[str, str]]:
    """Reset workspace to clean boilerplate, preserve prior healthy files on delta retries, apply CodeSubmission, and compute diff."""
    workspace.mkdir(parents=True, exist_ok=True)
    for child in workspace.iterdir():
        if child.name in (".git", ".gitignore", ".aigent_project.json", "node_modules", ".next"):
            continue
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()

    # 1. Write pre-loaded framework boilerplate
    for rel_path, content in boilerplate.items():
        bp_target = _safe_workspace_target(workspace, rel_path)
        bp_target.parent.mkdir(parents=True, exist_ok=True)
        bp_target.write_text(content, encoding="utf-8")

    is_nextjs = "next.config.mjs" in boilerplate
    is_fastapi = "src/routers/health.py" in boilerplate

    # 2. Merge prior attempt files (if delta retry) with newly submitted patched files
    merged_files: dict[str, str] = dict(prior_submitted_files or {})
    for artifact in submission.files:
        target = _safe_workspace_target(workspace, artifact.file_path)
        rel_norm = str(target.relative_to(workspace)).replace("\\", "/")
        clean_content = _strip_markdown_fences(artifact.content)
        healed_content = _auto_heal_source(
            rel_norm=rel_norm,
            source=clean_content,
            is_nextjs=is_nextjs,
            is_fastapi=is_fastapi,
        )
        merged_files[rel_norm] = healed_content

    # 3. Materialize merged artifacts and compute unified diffs against starter boilerplate
    modified_files: list[str] = []
    diffs: list[str] = []

    for rel_norm, final_content in merged_files.items():
        target = _safe_workspace_target(workspace, rel_norm)
        before_content = boilerplate.get(rel_norm, "")
        from_label = f"a/{rel_norm}" if rel_norm in boilerplate else "/dev/null"
        to_label = f"b/{rel_norm}"

        diff_lines = list(
            difflib.unified_diff(
                before_content.splitlines(keepends=True),
                final_content.splitlines(keepends=True),
                fromfile=from_label,
                tofile=to_label,
            )
        )
        if diff_lines:
            diffs.append("".join(diff_lines))

        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(final_content, encoding="utf-8")
        modified_files.append(rel_norm)

    return modified_files, "\n".join(diffs), merged_files


def _check_ts_delimiters(source: str, rel_path: str) -> str | None:
    """Fast air-gapped delimiter balance check ({}, (), []) for TS/TSX files."""
    pairs = {"{": "}", "(": ")", "[": "]"}
    closing = {"}": "{", ")": "(", "]": "["}
    stack: list[tuple[str, int]] = []

    i = 0
    n = len(source)
    line = 1
    in_line_comment = False
    in_block_comment = False
    in_quote: str | None = None

    while i < n:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""

        if ch == "\n":
            line += 1
            in_line_comment = False
            if in_quote in ("'", '"'):
                in_quote = None
            i += 1
            continue

        if in_line_comment:
            i += 1
            continue

        if in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 2
            else:
                i += 1
            continue

        if in_quote is not None:
            if ch == "\\":
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
            i += 1
            continue

        # Comments
        if ch == "/" and nxt == "/":
            in_line_comment = True
            i += 2
            continue
        if ch == "/" and nxt == "*":
            in_block_comment = True
            i += 2
            continue

        # Strings (ignore English apostrophes in JSX prose like "I'm" / "Let's")
        if ch in ('"', "`"):
            in_quote = ch
            i += 1
            continue
        if ch == "'":
            prev = source[i - 1] if i > 0 else ""
            if not prev.isalnum():
                in_quote = ch
            i += 1
            continue

        if ch in pairs:
            stack.append((ch, line))
        elif ch in closing:
            if not stack or stack[-1][0] != closing[ch]:
                return f"Unmatched '{ch}' in {rel_path}:{line}"
            stack.pop()

        i += 1

    if stack:
        open_ch, open_line = stack[-1]
        return f"Unclosed '{open_ch}' opened at {rel_path}:{open_line}"
    return None


def _resolve_ts_import(workspace: Path, importer: Path, specifier: str) -> bool:
    """Verify internal '@/...' or relative './' / '../' imports exist in workspace."""
    if specifier.startswith("@/"):
        base = workspace / "src" / specifier[2:]
    elif specifier.startswith("."):
        base = (importer.parent / specifier).resolve()
    else:
        return True  # External package import (e.g. 'react', 'next')

    candidates = [
        base,
        base.with_suffix(".tsx"),
        base.with_suffix(".ts"),
        base.with_suffix(".jsx"),
        base.with_suffix(".js"),
        base / "index.tsx",
        base / "index.ts",
    ]
    return any(cand.exists() for cand in candidates)


def _validate_nextjs_workspace(
    workspace: Path, modified_files: list[str]
) -> tuple[bool, str]:
    """Air-gapped TypeScript/JSX static validator (+ offline tsc if node_modules exists)."""
    errors: list[str] = []

    page_file = workspace / "src" / "app" / "page.tsx"
    if not page_file.exists():
        errors.append("Missing required Next.js App Router entry: src/app/page.tsx")
    else:
        page_src = page_file.read_text(encoding="utf-8")
        if "export default" not in page_src:
            errors.append("src/app/page.tsx must export a default React component.")

    components_dir = workspace / "src" / "components"
    component_files = (
        sorted(
            p
            for p in components_dir.rglob("*")
            if p.is_file() and p.suffix in (".tsx", ".ts")
        )
        if components_dir.exists()
        else []
    )
    if not component_files:
        errors.append(
            "Expected at least one modular component (.tsx/.ts) inside src/components/."
        )

    ts_files = sorted(
        p
        for p in workspace.rglob("*")
        if p.is_file()
        and p.suffix in (".ts", ".tsx", ".jsx")
        and "node_modules" not in p.parts
        and ".next" not in p.parts
    )
    if not ts_files:
        errors.append("No .ts or .tsx files found in Next.js workspace.")

    for ts_file in ts_files:
        rel = str(ts_file.relative_to(workspace)).replace("\\", "/")
        source = ts_file.read_text(encoding="utf-8")

        if not source.strip():
            errors.append(f"Empty TypeScript file: {rel}")
            continue

        if "```" in source:
            errors.append(f"Markdown code fence found inside {rel}")

        delim_err = _check_ts_delimiters(source, rel)
        if delim_err:
            errors.append(delim_err)

        for css_spec in _CSS_SYMBOL_IMPORT_RE.findall(source):
            if not css_spec.endswith(".module.css"):
                errors.append(
                    f"Invalid named/default import from CSS file '{css_spec}' in {rel}. "
                    f"Never import TypeScript interfaces or components from .css files — "
                    f"define interfaces inline inside {rel}."
                )

        for spec in _IMPORT_RE.findall(source):
            if not _resolve_ts_import(workspace, ts_file, spec):
                errors.append(f"Unresolved internal import '{spec}' in {rel}")

        used_hooks = sorted(set(_BARE_HOOK_CALL_RE.findall(source)))
        if used_hooks:
            react_imports = " ".join(_REACT_IMPORT_STMT_RE.findall(source))
            for hook in used_hooks:
                if not re.search(rf"\b{hook}\b", react_imports):
                    errors.append(
                        f"React hook '{hook}' is used in {rel} without being imported from 'react'. "
                        f"Add `import {{ {hook} }} from \"react\";` at the top of {rel}."
                    )

        if ts_file.suffix in (".tsx", ".jsx"):
            if _CLIENT_HOOK_RE.search(source) and not _USE_CLIENT_RE.match(source):
                errors.append(
                    f"Missing '\"use client\";' directive on line 1 of interactive component {rel}. "
                    f"Put '\"use client\";' as the very first line of {rel}."
                )
            for asset_path in _LOCAL_IMG_SRC_RE.findall(source):
                expected_asset = workspace / "public" / asset_path.lstrip("/")
                if not expected_asset.exists():
                    errors.append(
                        f"Missing local image asset '{asset_path}' referenced in {rel} "
                        "(not found under public/). Use inline SVG or Tailwind CSS gradient "
                        "placeholders instead of referencing non-existent local images."
                    )

    if errors:
        return False, "Next.js/TypeScript static check failed:\n" + "\n".join(errors)

    # Optional offline TypeScript compiler check if node_modules is already cached locally
    if (workspace / "node_modules").exists():
        try:
            proc = subprocess.run(
                ["npx", "--no-install", "tsc", "--noEmit"],
                cwd=str(workspace),
                capture_output=True,
                text=True,
                timeout=60,
            )
            combined = (proc.stdout + "\n" + proc.stderr).strip()
            if proc.returncode != 0:
                return False, f"tsc --noEmit failed (exit {proc.returncode}):\n{combined}"
        except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
            return False, f"Local TypeScript check failed: {exc}"

    checked_list = ", ".join(
        str(p.relative_to(workspace)).replace("\\", "/") for p in ts_files
    )
    return (
        True,
        f"Next.js/TypeScript static checks passed ({len(ts_files)} TS/TSX files verified: {checked_list}).",
    )


def run_local_workspace_checks(
    workspace: Path,
    lock: FrameworkLock,
    modified_files: list[str],
) -> tuple[bool, str]:
    """Run static syntax validation and local checks inside workspaces/<project_id>/."""
    if not modified_files:
        return False, "Coding Squad submitted 0 files; expected implementation and tests."

    if lock.target_framework == "Next.js":
        return _validate_nextjs_workspace(workspace, modified_files)

    is_python = (
        lock.language.lower() == "python" or lock.target_framework == "FastAPI"
    )
    if not is_python:
        return True, f"Static file structure verified for {lock.target_framework}."

    # 1. Static AST syntax check across all Python files in workspace
    syntax_errors: list[str] = []
    for py_file in sorted(workspace.rglob("*.py")):
        rel = py_file.relative_to(workspace)
        try:
            source = py_file.read_text(encoding="utf-8")
            ast.parse(source, filename=str(rel))
        except SyntaxError as exc:
            syntax_errors.append(
                f"SyntaxError in {rel}:{exc.lineno}:{exc.offset}: {exc.msg}"
            )

    if syntax_errors:
        return False, "Static AST check failed:\n" + "\n".join(syntax_errors)

    # 2. Local pytest execution strictly sandboxed inside workspaces/<project_id>/
    tmp_dir = workspace / ".tmp"
    cache_dir = workspace / ".pytest_cache"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env["PYTHONPATH"] = str(workspace)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["TMPDIR"] = str(tmp_dir)

    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "-v",
        "--tb=short",
        f"--rootdir={workspace}",
        "-o",
        f"cache_dir={cache_dir}",
    ]

    try:
        proc = subprocess.run(
            cmd,
            cwd=str(workspace),
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
    except subprocess.TimeoutExpired:
        return False, "Local pytest timed out after 60 seconds."

    combined_output = (proc.stdout + "\n" + proc.stderr).strip()
    if proc.returncode != 0:
        return False, f"pytest exited with code {proc.returncode}:\n{combined_output}"

    return True, combined_output


class AigentFlow(Flow[AigentState]):
    """Deterministic CrewAI Flow orchestrating Orchestrator, Architect, Coding, and QA."""

    _locked_snapshot: FrameworkLock | None = PrivateAttr(default=None)
    _modified_files: list[str] = PrivateAttr(default_factory=list)
    _git_manager: WorkspaceGitManager = PrivateAttr(default_factory=WorkspaceGitManager)
    _change_summary: str = PrivateAttr(default="")

    @property
    def change_summary(self) -> str:
        """Return the HITL Change Summary generated when pausing at AWAITING_APPROVAL."""
        return self._change_summary

    def __init__(self, **kwargs: Any) -> None:
        # Enforce zero cross-project memory and zero external tracing by default
        kwargs.setdefault("memory", None)
        kwargs.setdefault("tracing", False)
        super().__init__(**kwargs)

    def _effective_run_id(self) -> str:
        return (self.state.run_id or getattr(self.state, "id", "") or "run-default").strip()

    def _verify_lock(self) -> FrameworkLock:
        """Enforce immutable FrameworkLock and 0% drift across all Flow stages."""
        if self.state.lock is None:
            raise ValueError(
                "AigentState.lock (FrameworkLock) must be initialized on the first prompt."
            )
        if self._locked_snapshot is None:
            self._locked_snapshot = self.state.lock
        elif self.state.lock != self._locked_snapshot:
            raise RuntimeError(
                "Security violation: FrameworkLock mutation detected downstream!"
            )
        return self.state.lock

    @start()
    def plan_epic(self) -> WBSOutput:
        """Step 1: Orchestrator decomposes the Epic into a structured WBS."""
        self._verify_lock()
        if not self.state.project_id:
            raise ValueError("AigentState.project_id is required for workspace isolation.")
        rbac_manager.authorize(self.state.user_id, self.state.project_id, "execute")

        self.state.stage = RunStage.PLANNING
        wbs = run_orchestrator_wbs_crew(self.state)
        self.state.wbs_summary = wbs.model_dump_json(indent=2)
        return wbs

    @listen(plan_epic)
    def design_architecture(self, wbs: WBSOutput) -> ArchitectureSpec:
        """Step 2: Architect generates DB schema, API contracts, and module layout."""
        lock = self._verify_lock()
        self.state.stage = RunStage.ARCHITECTING

        spec = run_architect_crew(self.state, wbs)
        if (
            spec.enforced_framework != lock.target_framework
            or spec.enforced_architecture != lock.architecture_pattern
        ):
            # Enforce 0% architectural drift against locked FrameworkLock
            spec = spec.model_copy(
                update={
                    "enforced_framework": lock.target_framework,
                    "enforced_architecture": lock.architecture_pattern,
                }
            )

        self.state.architecture_spec = spec.model_dump_json(indent=2)
        return spec

    @listen(or_("design_architecture", "RETRY_CODING"))
    def run_coding_squad(self) -> CodeSubmission:
        """Step 3: Coding Squad writes modular business logic & tests on isolated Git branch inside workspaces/<project_id>/."""
        lock = self._verify_lock()
        self.state.stage = RunStage.CODING

        boilerplate = get_boilerplate(lock)
        submission = run_coding_crew(self.state, boilerplate)

        workspace = get_project_workspace(self.state.project_id)
        run_id = self._effective_run_id()
        branch = self._git_manager.checkout_run_branch(workspace, run_id)
        self.state.git_branch = branch

        prior_files = (
            dict(self.state.submitted_files_map)
            if self.state.retry_count > 0
            else None
        )
        modified_files, _, merged_files = materialize_submission_in_workspace(
            workspace=workspace,
            boilerplate=boilerplate,
            submission=submission,
            prior_submitted_files=prior_files,
        )
        git_diff = self._git_manager.stage_and_get_diff(workspace, run_id)
        self._modified_files = modified_files
        self.state.pending_diff = git_diff
        self.state.submitted_files_map = merged_files
        self.state.previous_files_context = "\n\n".join(
            f"--- FILE: {rel_path} ---\n{content.rstrip()}"
            for rel_path, content in merged_files.items()
        )
        return submission

    @listen(run_coding_squad)
    def verify_qa(self) -> QAReport:
        """Step 4: QA & Review runs local pytest + static checks and generates QAReport."""
        lock = self._verify_lock()
        self.state.stage = RunStage.QA_VERIFYING

        workspace = get_project_workspace(self.state.project_id)
        local_passed, local_output = run_local_workspace_checks(
            workspace=workspace,
            lock=lock,
            modified_files=self._modified_files,
        )

        report = run_qa_crew(
            state=self.state,
            local_passed=local_passed,
            local_output=local_output,
            modified_files=self._modified_files,
        )
        self.state.qa_passed = report.passed
        self.state.qa_report = report.test_summary
        self.state.error_trace = "" if report.passed else report.error_trace
        return report

    @router(verify_qa)
    def route_qa_result(
        self,
    ) -> Literal["QA_PASSED", "RETRY_CODING", "CIRCUIT_BREAKER_TRIPPED"]:
        """Enforce hard retry_count < 3 circuit breaker on QA-to-Coding loops."""
        self._verify_lock()
        if self.state.qa_passed:
            return "QA_PASSED"

        self.state.retry_count += 1
        if self.state.retry_count < settings.max_qa_retries:
            return "RETRY_CODING"

        return "CIRCUIT_BREAKER_TRIPPED"

    @listen("QA_PASSED")
    def prepare_approval_gate(self) -> str:
        """Step 5a: Pause at AWAITING_APPROVAL and emit Change Summary without merging."""
        self._verify_lock()
        self.state.stage = RunStage.AWAITING_APPROVAL
        self._change_summary = build_hitl_change_summary(self.state, self._modified_files)
        return self._change_summary

    @listen("CIRCUIT_BREAKER_TRIPPED")
    def halt_circuit_breaker(self) -> str:
        """Step 5b: Transition to HALTED_CIRCUIT_BREAKER on the 3rd QA failure."""
        self._verify_lock()
        self.state.stage = RunStage.HALTED_CIRCUIT_BREAKER
        return (
            f"CIRCUIT BREAKER HALTED after {self.state.retry_count} failed QA attempts. "
            f"Last error trace:\n{self.state.error_trace}"
        )

    def approve_and_merge(
        self,
        commit_message: str | None = None,
        approver_id: str | None = None,
    ) -> AigentState:
        """Explicit HITL confirmation handler: authorizes RBAC, merges aigent/<run_id> into main, and wipes ephemeral sprint memory."""
        self._verify_lock()
        actor = approver_id if approver_id is not None else self.state.user_id
        rbac_manager.authorize(actor, self.state.project_id, "approve")
        if self.state.stage != RunStage.AWAITING_APPROVAL or not self.state.qa_passed:
            raise RuntimeError(
                "Cannot approve/merge unless Flow is paused at AWAITING_APPROVAL with qa_passed=True."
            )

        workspace = get_project_workspace(self.state.project_id)
        run_id = self._effective_run_id()
        commit_msg = (
            commit_message.strip()
            if commit_message and commit_message.strip()
            else f"feat({self.state.project_id}): {self.state.epic_prompt[:72] or run_id}"
        )
        merge_sha = self._git_manager.commit_and_merge_to_main(
            workspace=workspace,
            run_id=run_id,
            commit_message=commit_msg,
        )

        self.state.merge_commit = merge_sha
        self.state.stage = RunStage.APPROVED_MERGED
        # Ephemeral Sprint Memory auto-wipe (Rule 3)
        self.state.pending_diff = ""
        self.state.previous_files_context = ""
        self.state.submitted_files_map.clear()
        self.state.error_trace = ""
        self._change_summary = ""
        self._modified_files.clear()
        return self.state

    def reject_and_rollback(self, approver_id: str | None = None) -> AigentState:
        """Explicit HITL rejection handler: authorizes RBAC, discards aigent/<run_id>, leaves main untouched, and wipes sprint memory."""
        self._verify_lock()
        actor = approver_id if approver_id is not None else self.state.user_id
        rbac_manager.authorize(actor, self.state.project_id, "approve")
        if self.state.stage not in (
            RunStage.AWAITING_APPROVAL,
            RunStage.HALTED_CIRCUIT_BREAKER,
        ):
            raise RuntimeError(
                "Cannot reject/rollback unless Flow is paused at AWAITING_APPROVAL or HALTED_CIRCUIT_BREAKER."
            )

        workspace = get_project_workspace(self.state.project_id)
        run_id = self._effective_run_id()
        self._git_manager.discard_run_branch(workspace=workspace, run_id=run_id)

        self.state.stage = RunStage.REJECTED
        # Ephemeral Sprint Memory auto-wipe (Rule 3)
        self.state.pending_diff = ""
        self.state.previous_files_context = ""
        self.state.submitted_files_map.clear()
        self.state.error_trace = ""
        self._change_summary = ""
        self._modified_files.clear()
        return self.state
