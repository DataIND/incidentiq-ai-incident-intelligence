"""Domain enumerations shared by models, schemas, services and agents."""

from enum import StrEnum

EMBEDDING_DIMENSIONS = 768


class Severity(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


SEVERITY_RANK = {Severity.LOW: 0, Severity.MEDIUM: 1, Severity.HIGH: 2, Severity.CRITICAL: 3}


class IncidentStatus(StrEnum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    INVESTIGATING = "investigating"
    MITIGATED = "mitigated"
    RESOLVED = "resolved"
    CLOSED = "closed"


ACTIVE_INCIDENT_STATUSES = (
    IncidentStatus.OPEN,
    IncidentStatus.ACKNOWLEDGED,
    IncidentStatus.INVESTIGATING,
    IncidentStatus.MITIGATED,
)

# Allowed status transitions. Reopening goes back to INVESTIGATING so MTTA is preserved.
INCIDENT_TRANSITIONS: dict[IncidentStatus, frozenset[IncidentStatus]] = {
    IncidentStatus.OPEN: frozenset(
        {IncidentStatus.ACKNOWLEDGED, IncidentStatus.INVESTIGATING, IncidentStatus.RESOLVED}
    ),
    IncidentStatus.ACKNOWLEDGED: frozenset(
        {IncidentStatus.INVESTIGATING, IncidentStatus.MITIGATED, IncidentStatus.RESOLVED}
    ),
    IncidentStatus.INVESTIGATING: frozenset({IncidentStatus.MITIGATED, IncidentStatus.RESOLVED}),
    IncidentStatus.MITIGATED: frozenset({IncidentStatus.INVESTIGATING, IncidentStatus.RESOLVED}),
    IncidentStatus.RESOLVED: frozenset({IncidentStatus.INVESTIGATING, IncidentStatus.CLOSED}),
    IncidentStatus.CLOSED: frozenset(),
}


class IncidentEventType(StrEnum):
    CREATED = "created"
    STATUS_CHANGED = "status_changed"
    ASSIGNED = "assigned"
    UPDATED = "updated"
    COMMENT = "comment"
    ALERT_LINKED = "alert_linked"
    INVESTIGATION = "investigation"
    REMEDIATION = "remediation"


class AlertStatus(StrEnum):
    FIRING = "firing"
    RESOLVED = "resolved"


class LogLevel(StrEnum):
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class DocumentType(StrEnum):
    RUNBOOK = "runbook"
    ARCHITECTURE = "architecture"
    POSTMORTEM = "postmortem"
    OTHER = "other"


class ProcessingStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class InvestigationStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


ACTIVE_INVESTIGATION_STATUSES = (InvestigationStatus.QUEUED, InvestigationStatus.RUNNING)


class StepStatus(StrEnum):
    SUCCEEDED = "succeeded"
    DEGRADED = "degraded"
    FAILED = "failed"


class EvidenceKind(StrEnum):
    LOG = "log"
    ALERT = "alert"
    METRIC = "metric"
    INCIDENT = "incident"
    DOCUMENT = "document"


class RootCauseCategory(StrEnum):
    DEPLOYMENT = "deployment"
    CONFIGURATION = "configuration"
    DATABASE = "database"
    DEPENDENCY = "dependency"
    CAPACITY = "capacity"
    NETWORK = "network"
    SECURITY = "security"
    CODE_DEFECT = "code_defect"
    UNKNOWN = "unknown"


# Models confuse neighbouring categories, such as network and dependency, without this.
ROOT_CAUSE_GUIDE = """\
- deployment: a new release or rollout started the problem
- configuration: a wrong or missing setting, secret or limit
- database: queries, locks, connections, replication or storage of a database
- dependency: another service or an external provider fails or is slow
- capacity: not enough memory, CPU, disk or instances for the load
- network: the path between systems: DNS, routing, firewalls, TLS certificates
- security: an attack, abuse or leaked credentials
- code_defect: a bug that no recent release introduced
- unknown: the evidence does not show the cause"""


class HypothesisVerdict(StrEnum):
    PROPOSED = "proposed"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"


class ActionType(StrEnum):
    RESTART_SERVICE = "restart_service"
    SCALE_SERVICE = "scale_service"
    ROLLBACK_DEPLOYMENT = "rollback_deployment"
    CLEAR_CACHE = "clear_cache"
    MANUAL = "manual"


class ActionRisk(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


RISK_RANK = {ActionRisk.LOW: 0, ActionRisk.MEDIUM: 1, ActionRisk.HIGH: 2}


class ActionStatus(StrEnum):
    PROPOSED = "proposed"  # advisory step carried out by a human
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    EXECUTING = "executing"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class ApprovalDecision(StrEnum):
    APPROVED = "approved"
    REJECTED = "rejected"


class TaskName(StrEnum):
    """Names of background tasks, so publishers do not import worker modules."""

    PROCESS_DOCUMENT = "documents.process"
    INGEST_LOG_FILE = "logs.ingest_file"
    INCIDENT_CREATED = "alerts.incident_created"
    RUN_INVESTIGATION = "investigations.run"
    REQUEST_APPROVAL = "remediations.request_approval"
    EXECUTE_REMEDIATION = "remediations.execute"
    RECOVER_STALLED = "maintenance.recover_stalled"
    PURGE_EXPIRED = "maintenance.purge_expired"
