"""Permissions and the built-in roles that bundle them."""

from enum import StrEnum


class Permission(StrEnum):
    INCIDENT_READ = "incident:read"
    INCIDENT_WRITE = "incident:write"
    SERVICE_READ = "service:read"
    SERVICE_WRITE = "service:write"
    LOG_READ = "log:read"
    LOG_WRITE = "log:write"
    ALERT_READ = "alert:read"
    DOCUMENT_READ = "document:read"
    DOCUMENT_WRITE = "document:write"
    INVESTIGATION_READ = "investigation:read"
    INVESTIGATION_RUN = "investigation:run"
    REMEDIATION_APPROVE = "remediation:approve"
    ANALYTICS_READ = "analytics:read"
    USER_MANAGE = "user:manage"
    AUDIT_READ = "audit:read"


ADMIN_ROLE = "admin"

_READ = [
    Permission.INCIDENT_READ,
    Permission.SERVICE_READ,
    Permission.LOG_READ,
    Permission.ALERT_READ,
    Permission.DOCUMENT_READ,
    Permission.INVESTIGATION_READ,
    Permission.ANALYTICS_READ,
]
_ENGINEER = [
    *_READ,
    Permission.INCIDENT_WRITE,
    Permission.LOG_WRITE,
    Permission.DOCUMENT_WRITE,
    Permission.INVESTIGATION_RUN,
]

DEFAULT_ROLES: dict[str, tuple[str, list[Permission]]] = {
    ADMIN_ROLE: ("Full access, including users and roles", list(Permission)),
    "incident_commander": (
        "Runs incidents and approves remediation",
        [*_ENGINEER, Permission.SERVICE_WRITE, Permission.REMEDIATION_APPROVE],
    ),
    "engineer": ("Investigates incidents; cannot approve remediation", _ENGINEER),
    "viewer": ("Read-only access", _READ),
}
