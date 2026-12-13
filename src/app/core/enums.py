from enum import StrEnum


class Role(StrEnum):
    """Human and API key authorization roles ordered by privilege."""

    VIEWER = "viewer"
    MARKETER = "marketer"
    MANAGER = "manager"
    ADMIN = "admin"


ROLE_HIERARCHY: dict[Role, int] = {
    Role.VIEWER: 1,
    Role.MARKETER: 2,
    Role.MANAGER: 3,
    Role.ADMIN: 4,
}


class Channel(StrEnum):
    """Supported messaging channels."""

    EMAIL = "email"
    SMS = "sms"
    PUSH = "push"


class ConsentStatus(StrEnum):
    """Customer consent states per channel."""

    OPTED_IN = "opted_in"
    OPTED_OUT = "opted_out"


class ActorType(StrEnum):
    """Actor types recorded in audit logs."""

    USER = "user"
    API_KEY = "api_key"
    SYSTEM = "system"


class CampaignStatus(StrEnum):
    """Campaign lifecycle states."""

    DRAFT = "draft"
    SCHEDULED = "scheduled"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


CAMPAIGN_ALLOWED_TRANSITIONS: dict[CampaignStatus, set[CampaignStatus]] = {
    CampaignStatus.DRAFT: {CampaignStatus.SCHEDULED, CampaignStatus.CANCELLED},
    CampaignStatus.SCHEDULED: {
        CampaignStatus.RUNNING,
        CampaignStatus.PAUSED,
        CampaignStatus.CANCELLED,
    },
    CampaignStatus.RUNNING: {
        CampaignStatus.PAUSED,
        CampaignStatus.COMPLETED,
        CampaignStatus.CANCELLED,
    },
    CampaignStatus.PAUSED: {CampaignStatus.RUNNING, CampaignStatus.CANCELLED},
    CampaignStatus.COMPLETED: set(),
    CampaignStatus.CANCELLED: set(),
}


class SegmentMode(StrEnum):
    """How a segment contributes to campaign audience."""

    INCLUDE = "include"
    EXCLUDE = "exclude"


class MessageStatus(StrEnum):
    """Message delivery lifecycle states."""

    QUEUED = "queued"
    SENDING = "sending"
    SENT = "sent"
    DELIVERED = "delivered"
    OPENED = "opened"
    CLICKED = "clicked"
    FAILED = "failed"
    DEAD = "dead"


MESSAGE_STATUS_RANK: dict[MessageStatus, int] = {
    MessageStatus.QUEUED: 1,
    MessageStatus.SENDING: 2,
    MessageStatus.SENT: 3,
    MessageStatus.DELIVERED: 4,
    MessageStatus.OPENED: 5,
    MessageStatus.CLICKED: 6,
    MessageStatus.FAILED: 0,
    MessageStatus.DEAD: 0,
}


class MessageEventType(StrEnum):
    """Webhook and provider message event types."""

    SENT = "sent"
    DELIVERED = "delivered"
    OPENED = "opened"
    CLICKED = "clicked"
    BOUNCED = "bounced"
    UNSUBSCRIBED = "unsubscribed"
    FAILED = "failed"


EVENT_TO_STATUS: dict[MessageEventType, MessageStatus] = {
    MessageEventType.SENT: MessageStatus.SENT,
    MessageEventType.DELIVERED: MessageStatus.DELIVERED,
    MessageEventType.OPENED: MessageStatus.OPENED,
    MessageEventType.CLICKED: MessageStatus.CLICKED,
}


class JobStatus(StrEnum):
    """Generic background job states."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ImportStatus(StrEnum):
    """CSV import job states."""

    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class TaskStatus(StrEnum):
    """Marketing task states."""

    TODO = "todo"
    IN_PROGRESS = "in_progress"
    REVIEW = "review"
    DONE = "done"


class TaskPriority(StrEnum):
    """Marketing task priority levels."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class SequenceEnrollmentStatus(StrEnum):
    """Automation sequence enrollment states."""

    ACTIVE = "active"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class ReportRunStatus(StrEnum):
    """Scheduled report run states."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
