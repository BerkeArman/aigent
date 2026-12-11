from __future__ import annotations

from enum import Enum
from typing import Literal

Action = Literal["read", "execute", "approve"]


class Role(str, Enum):
    """Project-scoped RBAC roles."""

    ADMIN = "ADMIN"
    ENGINEER = "ENGINEER"
    VIEWER = "VIEWER"


_ROLE_PERMISSIONS: dict[Role, frozenset[str]] = {
    Role.VIEWER: frozenset({"read"}),
    Role.ENGINEER: frozenset({"read", "execute"}),
    Role.ADMIN: frozenset({"read", "execute", "approve"}),
}

_VALID_ACTIONS: frozenset[str] = frozenset({"read", "execute", "approve"})

_DEFAULT_OWNER = "berke"
_DEFAULT_PROJECTS: tuple[str, ...] = (
    "proj-alpha",
    "proj-demo",
    "proj-cb-test",
    "proj-phase2-tasks",
    "proj-website-demo",
)


class AccessDeniedError(PermissionError):
    """Raised when a user lacks permission for a project-scoped action."""


class ProjectRBAC:
    """In-memory project-scoped RBAC registry enforcing user_id -> project_id isolation."""

    def __init__(self, seed_defaults: bool = True) -> None:
        self._grants: dict[str, dict[str, Role]] = {}
        if seed_defaults:
            for project_id in _DEFAULT_PROJECTS:
                self.grant_access(_DEFAULT_OWNER, project_id, Role.ADMIN)

    @staticmethod
    def _normalize_id(value: str, label: str) -> str:
        cleaned = value.strip() if isinstance(value, str) else ""
        if not cleaned:
            raise AccessDeniedError(f"Missing required {label} for RBAC authorization.")
        return cleaned

    def grant_access(self, user_id: str, project_id: str, role: Role) -> None:
        """Grant a user a specific Role on a project."""
        uid = self._normalize_id(user_id, "user_id")
        pid = self._normalize_id(project_id, "project_id")
        if not isinstance(role, Role):
            role = Role(role)
        self._grants.setdefault(pid, {})[uid] = role

    def revoke_access(self, user_id: str, project_id: str) -> None:
        """Revoke a user's access from a project."""
        uid = self._normalize_id(user_id, "user_id")
        pid = self._normalize_id(project_id, "project_id")
        project_grants = self._grants.get(pid)
        if project_grants is not None:
            project_grants.pop(uid, None)
            if not project_grants:
                self._grants.pop(pid, None)

    def get_role(self, user_id: str, project_id: str) -> Role | None:
        """Return the user's Role for a project, or None if unauthorized."""
        uid = user_id.strip() if isinstance(user_id, str) else ""
        pid = project_id.strip() if isinstance(project_id, str) else ""
        if not uid or not pid:
            return None
        return self._grants.get(pid, {}).get(uid)

    def register_project_owner(self, user_id: str, project_id: str) -> None:
        """Bind a newly initialized project to its creator with ADMIN privileges."""
        uid = self._normalize_id(user_id, "user_id")
        pid = self._normalize_id(project_id, "project_id")
        existing = self._grants.get(pid)
        if existing and existing.get(uid) != Role.ADMIN:
            raise AccessDeniedError(
                f"Project '{pid}' is already registered; user '{uid}' cannot claim ownership."
            )
        self.grant_access(uid, pid, Role.ADMIN)

    def authorize(self, user_id: str, project_id: str, action: Action) -> Role:
        """Validate that user_id is authorized to perform action on project_id."""
        uid = self._normalize_id(user_id, "user_id")
        pid = self._normalize_id(project_id, "project_id")
        if action not in _VALID_ACTIONS:
            raise ValueError(f"Unknown RBAC action: {action!r}")

        role = self._grants.get(pid, {}).get(uid)
        if role is None:
            raise AccessDeniedError(
                f"Access denied: user '{uid}' has no access to project '{pid}'."
            )
        if action not in _ROLE_PERMISSIONS[role]:
            raise AccessDeniedError(
                f"Access denied: user '{uid}' with role '{role.value}' "
                f"cannot perform '{action}' on project '{pid}'."
            )
        return role


rbac_manager = ProjectRBAC(seed_defaults=True)


def register_project_owner(user_id: str, project_id: str) -> None:
    """Register user_id as ADMIN owner on a new project in the global rbac_manager."""
    rbac_manager.register_project_owner(user_id, project_id)
