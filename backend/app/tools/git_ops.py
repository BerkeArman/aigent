from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

_WORKSPACE_GITIGNORE = (
    "__pycache__/\n"
    ".pytest_cache/\n"
    ".tmp/\n"
    "node_modules/\n"
    ".next/\n"
    ".aigent_project.json\n"
)

_SAFE_RUN_ID_RE = re.compile(r"[^a-zA-Z0-9._-]+")


class GitSandboxError(RuntimeError):
    """Raised when a sandboxed Git operation inside workspaces/<project_id>/ fails."""


class WorkspaceGitManager:
    """Project-scoped Git manager confined strictly inside workspaces/<project_id>/."""

    @staticmethod
    def _branch_name(run_id: str) -> str:
        cleaned = _SAFE_RUN_ID_RE.sub("-", (run_id or "").strip()).strip("-.")
        if not cleaned:
            raise ValueError(f"Invalid run_id for Git branch isolation: {run_id!r}")
        return f"aigent/{cleaned}"

    @staticmethod
    def _run_git(
        workspace: Path,
        args: list[str],
        *,
        check: bool = True,
    ) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env["GIT_TERMINAL_PROMPT"] = "0"
        proc = subprocess.run(
            ["git", *args],
            cwd=str(workspace),
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        if check and proc.returncode != 0:
            err = (proc.stderr or proc.stdout).strip()
            raise GitSandboxError(
                f"git {' '.join(args)} failed in {workspace} (exit {proc.returncode}): {err}"
            )
        return proc

    def _has_main_commit(self, workspace: Path) -> bool:
        proc = self._run_git(
            workspace, ["rev-parse", "--verify", "refs/heads/main"], check=False
        )
        return proc.returncode == 0

    def _branch_exists(self, workspace: Path, branch: str) -> bool:
        proc = self._run_git(
            workspace, ["show-ref", "--verify", "--quiet", f"refs/heads/{branch}"], check=False
        )
        return proc.returncode == 0

    def current_branch(self, workspace: Path) -> str:
        """Return the currently checked-out branch name inside the workspace."""
        proc = self._run_git(workspace, ["rev-parse", "--abbrev-ref", "HEAD"])
        return proc.stdout.strip()

    def ensure_repo(self, workspace: Path) -> None:
        """Initialize an isolated Git repo on `main` with local bot identity and `.gitignore`."""
        workspace.mkdir(parents=True, exist_ok=True)
        if not (workspace / ".git").exists():
            self._run_git(workspace, ["init", "-b", "main"])

        self._run_git(workspace, ["config", "user.name", "AIGENT Local Bot"])
        self._run_git(workspace, ["config", "user.email", "aigent@airgapped.local"])
        self._run_git(workspace, ["config", "commit.gpgsign", "false"])

        gitignore_path = workspace / ".gitignore"
        if not gitignore_path.exists():
            gitignore_path.write_text(_WORKSPACE_GITIGNORE, encoding="utf-8")

        if not self._has_main_commit(workspace):
            self._run_git(workspace, ["add", ".gitignore"])
            self._run_git(
                workspace,
                ["commit", "--allow-empty", "-m", "chore: initialize AIGENT sandbox baseline"],
            )

    def checkout_run_branch(self, workspace: Path, run_id: str) -> str:
        """Ensure `main` is clean and create/checkout isolated feature branch `aigent/<run_id>`."""
        self.ensure_repo(workspace)
        branch = self._branch_name(run_id)

        # Clean any uncommitted work from an earlier retry attempt (preserving gitignored node_modules/.next)
        self._run_git(workspace, ["reset", "--hard", "HEAD"])
        self._run_git(workspace, ["clean", "-fd"])

        # Always branch cleanly from `main`
        self._run_git(workspace, ["checkout", "main"])
        self._run_git(workspace, ["checkout", "-B", branch, "main"])
        return branch

    def stage_and_get_diff(self, workspace: Path, run_id: str) -> str:
        """Stage all workspace changes on `aigent/<run_id>` and return `git diff --cached main`."""
        branch = self._branch_name(run_id)
        current = self.current_branch(workspace)
        if current != branch:
            raise GitSandboxError(
                f"Expected to be on feature branch '{branch}', found '{current}'."
            )

        self._run_git(workspace, ["add", "-A"])
        diff_proc = self._run_git(workspace, ["diff", "--cached", "main"])
        return diff_proc.stdout

    def commit_and_merge_to_main(
        self, workspace: Path, run_id: str, commit_message: str
    ) -> str:
        """Commit staged changes on `aigent/<run_id>`, merge `--no-ff` to `main`, delete branch, return merge SHA."""
        branch = self._branch_name(run_id)
        if not self._branch_exists(workspace, branch):
            raise GitSandboxError(f"Feature branch '{branch}' does not exist in {workspace}.")

        if self.current_branch(workspace) != branch:
            self._run_git(workspace, ["checkout", branch])

        self._run_git(workspace, ["add", "-A"])
        has_staged = self._run_git(workspace, ["diff", "--cached", "--quiet"], check=False)
        if has_staged.returncode != 0:
            self._run_git(workspace, ["commit", "-m", commit_message])

        self._run_git(workspace, ["checkout", "main"])
        self._run_git(
            workspace,
            ["merge", "--no-ff", branch, "-m", f"Merge {branch}: {commit_message}"],
        )
        self._run_git(workspace, ["branch", "-d", branch])

        sha_proc = self._run_git(workspace, ["rev-parse", "HEAD"])
        return sha_proc.stdout.strip()

    def discard_run_branch(self, workspace: Path, run_id: str) -> None:
        """Discard uncommitted changes, return to `main`, and force-delete `aigent/<run_id>`."""
        if not (workspace / ".git").exists():
            return

        branch = self._branch_name(run_id)
        self._run_git(workspace, ["reset", "--hard", "HEAD"])
        self._run_git(workspace, ["clean", "-fd"])
        self._run_git(workspace, ["checkout", "main"])
        if self._branch_exists(workspace, branch):
            self._run_git(workspace, ["branch", "-D", branch])
