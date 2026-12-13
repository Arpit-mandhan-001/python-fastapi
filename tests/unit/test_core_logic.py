import time
import uuid

import pytest

from app.core.enums import CampaignStatus
from app.core.errors import ConflictError, DomainValidationError, UnauthorizedError
from app.core.security import sign_webhook_payload, verify_webhook_signature
from app.modules.analytics.service import calculate_engagement_score
from app.modules.campaigns.models import Campaign
from app.modules.campaigns.service import transition_campaign_status
from app.modules.segments.compiler import compile_rule_tree
from app.modules.tasks.service import has_dependency_cycle


def test_campaign_state_machine_allowed_and_illegal():
    c = Campaign(name="Test", channel="email", status=CampaignStatus.DRAFT.value, version=1)
    assert transition_campaign_status(c, CampaignStatus.SCHEDULED) == CampaignStatus.SCHEDULED
    assert c.version == 2
    assert transition_campaign_status(c, CampaignStatus.RUNNING) == CampaignStatus.RUNNING
    assert transition_campaign_status(c, CampaignStatus.PAUSED) == CampaignStatus.PAUSED
    assert transition_campaign_status(c, CampaignStatus.RUNNING) == CampaignStatus.RUNNING
    assert transition_campaign_status(c, CampaignStatus.COMPLETED) == CampaignStatus.COMPLETED

    with pytest.raises(ConflictError):
        transition_campaign_status(c, CampaignStatus.RUNNING)


def test_segment_rule_compiler_whitelist():
    expr = compile_rule_tree(
        {
            "op": "AND",
            "children": [
                {"field": "email", "operator": "contains", "value": "@example.com"},
                {"field": "tag", "operator": "has_tag", "value": "vip"},
                {"field": "attributes.plan", "operator": "eq", "value": "pro"},
            ],
        }
    )
    assert expr is not None

    with pytest.raises(DomainValidationError):
        compile_rule_tree({"field": "password_hash", "operator": "eq", "value": "x"})


def test_task_dependency_cycle_detection():
    a, b, c = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    graph = {a: [b], b: [c]}
    # c -> a would create a -> b -> c -> a
    assert has_dependency_cycle(graph, c, a) is True
    # self-loop
    assert has_dependency_cycle(graph, a, a) is True
    # valid edge: d -> a
    d = uuid.uuid4()
    assert has_dependency_cycle(graph, d, a) is False


def test_engagement_score_bounds():
    score, tier = calculate_engagement_score(
        delivered=2, opened=2, clicked=2, bounced=0, unsubscribed=0
    )
    assert score == 74.0
    assert tier == "champion"

    zero_score, zero_tier = calculate_engagement_score(
        delivered=1, opened=0, clicked=0, bounced=1, unsubscribed=1
    )
    assert zero_score == 0.0
    assert zero_tier == "inactive"


def test_webhook_hmac_verification():
    ts = str(int(time.time()))
    body = b'{"event_id":"e1"}'
    sig = sign_webhook_payload(ts, body)
    verify_webhook_signature(ts, body, sig)

    with pytest.raises(UnauthorizedError):
        verify_webhook_signature(ts, body, "bad-signature")

    stale_ts = str(int(time.time()) - 1000)
    stale_sig = sign_webhook_payload(stale_ts, body)
    with pytest.raises(UnauthorizedError):
        verify_webhook_signature(stale_ts, body, stale_sig)
