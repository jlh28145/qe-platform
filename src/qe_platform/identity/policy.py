"""Project authorization for principals derived from verified credentials."""

from dataclasses import dataclass
from typing import Literal

Action = Literal[
    "read",
    "publish",
    "execute",
    "ingest",
    "manage_targets",
    "create_run",
    "close_run",
    "evaluate_gate",
]


@dataclass(frozen=True)
class Principal:
    subject: str
    project: str
    kind: Literal["human", "ci"]
    roles: frozenset[str] = frozenset()
    scopes: frozenset[str] = frozenset()
    issuer: str = ""


def allowed(principal: Principal | None, action: Action, project: str) -> bool:
    if principal is None or not principal.subject or principal.project != project:
        return False
    if principal.kind == "ci":
        return action == "ingest" and "attempts:ingest" in principal.scopes
    roles = {
        "read": {"viewer", "executor", "author", "reviewer", "admin"},
        "publish": {"author", "admin"},
        "execute": {"executor", "admin"},
        "ingest": {"author", "admin"},
        "manage_targets": {"author", "admin"},
        "create_run": {"author", "admin"},
        "close_run": {"author", "admin"},
        "evaluate_gate": {"reviewer", "admin"},
    }
    return bool(principal.roles & roles[action])
