"""Import all SQLAlchemy models so Base.metadata registers every table."""

from app.modules.audit.models import AuditLog  # noqa: F401
from app.modules.auth.models import APIKey, RateLimitHit, RefreshToken, User  # noqa: F401
from app.modules.automation.models import (  # noqa: F401
    AutomationRule,
    Sequence,
    SequenceEnrollment,
    SequenceStep,
)
from app.modules.campaigns.models import (  # noqa: F401
    Campaign,
    CampaignAudience,
    CampaignSegment,
    CampaignVariant,
)
from app.modules.customers.models import (  # noqa: F401
    Consent,
    ConsentEvent,
    Customer,
    CustomerTag,
    Tag,
)
from app.modules.imports.models import ImportError, ImportJob  # noqa: F401
from app.modules.messaging.models import (  # noqa: F401
    Job,
    Message,
    MessageEvent,
    WorkerHeartbeat,
)
from app.modules.reports.models import ReportDefinition, ReportRun  # noqa: F401
from app.modules.segments.models import Segment  # noqa: F401
from app.modules.tasks.models import (  # noqa: F401
    Notification,
    Task,
    TaskActivity,
    TaskComment,
    TaskDependency,
    TaskTemplate,
    TaskTemplateItem,
)
from app.modules.templates.models import MessageTemplate, TemplateVersion  # noqa: F401
