"""Reward collection instructions — models and claim response mapping (no DB)."""

from __future__ import annotations

from datetime import datetime
from datetime import timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from api.app_factory import setup_app
from api.reward_router import to_claim_resource
from api.reward_router import to_reward_resource
from fastapi.testclient import TestClient
from models.recognition import RuleType
from models.reward import RewardCreate
from models.reward import RewardUpdate
from models.users import UserRole
from pydantic import ValidationError
from services.recognition_rules import Rule
from services.reward_service import ClaimRecord
from services.reward_service import RewardAlreadyClaimedError
from services.reward_service import RewardRecord

NOW = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)
AUTH = {"Authorization": "Bearer tok"}


def _reward(**changes) -> RewardRecord:
    fields = dict(
        reward_id=3,
        owner_id=7,
        name="Campus Café Voucher",
        description="A complimentary drink.",
        collection_instructions="Show your claim confirmation at the café till.",
        rule=Rule(type=RuleType.NONE, threshold=None, category=None, item_id=None),
        point_cost=10,
        created_at=NOW,
        updated_at=NOW,
    )
    fields.update(changes)
    return RewardRecord(**fields)


def test_reward_create_accepts_optional_collection_instructions():
    created = RewardCreate(
        name="Sticker pack",
        description="Campus stickers",
        collection_instructions="Collect from the student centre desk on weekdays.",
        eligibility={"type": "none"},
        point_cost=5,
    )
    assert "student centre" in created.collection_instructions
    bare = RewardCreate(
        name="Sticker pack",
        eligibility={"type": "none"},
    )
    assert bare.collection_instructions is None


def test_reward_update_can_clear_collection_instructions_with_empty_string():
    update = RewardUpdate(collection_instructions="")
    assert update.collection_instructions == ""
    with pytest.raises(ValidationError):
        RewardUpdate(collection_instructions=None)


def test_reward_and_claim_resources_expose_instructions_honestly():
    with_instructions = to_reward_resource(_reward())
    assert (
        with_instructions.attributes.collection_instructions
        == "Show your claim confirmation at the café till."
    )
    without = to_reward_resource(_reward(collection_instructions=None))
    assert without.attributes.collection_instructions is None

    claim = to_claim_resource(
        ClaimRecord(
            reward_claim_id=11,
            reward_id=3,
            user_id=9,
            points_spent=10,
            claimed_at=NOW,
            available_points=40,
            reward_name="Campus Café Voucher",
            collection_instructions="Show your claim confirmation at the café till.",
        )
    )
    assert claim.attributes.reward_name == "Campus Café Voucher"
    assert "café till" in claim.attributes.collection_instructions


def test_claim_route_returns_reward_name_and_instructions():
    services = MagicMock()
    services.auth_service.decode_access_token.return_value = SimpleNamespace(user_id=9)
    services.auth_service.user_service.get_user.return_value = SimpleNamespace(
        user_id=9, roles=(UserRole.STUDENT,)
    )
    services.reward_service.claim_reward.return_value = ClaimRecord(
        reward_claim_id=11,
        reward_id=3,
        user_id=9,
        points_spent=10,
        claimed_at=NOW,
        available_points=40,
        reward_name="Campus Café Voucher",
        collection_instructions=None,
    )
    client = TestClient(setup_app(services))
    response = client.post("/rewards/3/claims", headers=AUTH)
    assert response.status_code == 201, response.text
    attrs = response.json()["data"]["attributes"]
    assert attrs["reward_name"] == "Campus Café Voucher"
    assert attrs.get("collection_instructions") is None


def test_duplicate_claim_still_rejected():
    services = MagicMock()
    services.auth_service.decode_access_token.return_value = SimpleNamespace(user_id=9)
    services.auth_service.user_service.get_user.return_value = SimpleNamespace(
        user_id=9, roles=(UserRole.STUDENT,)
    )
    services.reward_service.claim_reward.side_effect = RewardAlreadyClaimedError()
    client = TestClient(setup_app(services))
    response = client.post("/rewards/3/claims", headers=AUTH)
    assert response.status_code == 409
    assert response.json()["errors"][0]["code"] == "reward_already_claimed"
