import random
import uuid

import pytest
from django.core.management import call_command

from contexts.labs.models import LabTemplate
from contexts.labs.services import create_session, exchange_launch_token
from tests.test_labs_s3 import _user

pytestmark = pytest.mark.django_db


def test_lab_004_publish_six_of_fifteen_without_changing_existing_sessions() -> None:
    call_command("loaddata", "fixtures/demo/labs_s3.json", verbosity=0)
    template = LabTemplate.objects.get(slug="shop-lab")
    legacy_user = _user("legacy-shop@example.test")
    legacy_key = uuid.uuid4()
    old, _ = create_session(
        user_id=legacy_user.id, template_id=template.id, idempotency_key=legacy_key
    )
    old_config = list(old.defects.order_by("position").values_list("defect__code", "params"))

    call_command("seed_shop_lab", verbosity=0)
    call_command("seed_shop_lab", verbosity=0)
    catalog = template.versions.get(is_published=True)
    assert catalog.version == "1.0.0-s6"
    codes = list(catalog.defects.order_by("code").values_list("code", flat=True))
    assert codes == [f"LD-{number:02d}" for number in range(1, 16)]

    same, token = create_session(
        user_id=legacy_user.id, template_id=template.id, idempotency_key=legacy_key
    )
    assert same.id == old.id
    assert same.template_version.version == "1.0.0-s3"
    assert same.template_version.defects.count() == 5
    assert len(old_config) == 3
    assert (
        list(same.defects.order_by("position").values_list("defect__code", "params")) == old_config
    )
    _, _, legacy_behaviors = exchange_launch_token(token)
    assert len(legacy_behaviors) == 3

    current_user = _user("current-shop@example.test")
    current, token = create_session(
        user_id=current_user.id, template_id=template.id, idempotency_key=uuid.uuid4()
    )
    selection = list(current.defects.order_by("position").values_list("defect__code", flat=True))
    assert current.template_version_id == catalog.id
    assert selection == random.Random(current.seed).sample(codes, 6)
    _, _, current_behaviors = exchange_launch_token(token)
    assert len(current_behaviors) == 6
    assert all(set(behavior) == {"key", "params"} for behavior in current_behaviors)


@pytest.mark.parametrize("slug", ["booking-lab", "orders-lab"])
def test_practice_catalog_upgrade_keeps_legacy_session_and_seed(slug: str) -> None:
    call_command("loaddata", "fixtures/demo/labs_practice.json", verbosity=0)
    template = LabTemplate.objects.get(slug=slug)
    user = _user("legacy-practice@example.test")
    key = uuid.uuid4()
    previous, _ = create_session(user_id=user.id, template_id=template.id, idempotency_key=key)
    previous_case = previous.defects.get().defect.behavior_key

    call_command("seed_shop_lab", verbosity=0)
    call_command("seed_shop_lab", verbosity=0)
    current = template.versions.get(is_published=True)
    assert current.version == "1.1.0"
    pool = list(current.defects.order_by("code").values_list("code", flat=True))
    assert len(pool) == 3

    retried, token = create_session(user_id=user.id, template_id=template.id, idempotency_key=key)
    assert retried.id == previous.id
    assert retried.template_version.version == "1.0.0"
    assert retried.defects.get().defect.behavior_key == previous_case
    _, _, legacy_behaviors = exchange_launch_token(token)
    assert len(legacy_behaviors) == 1

    fresh_user = _user("fresh-practice@example.test")
    fresh, _ = create_session(
        user_id=fresh_user.id, template_id=template.id, idempotency_key=uuid.uuid4()
    )
    assert fresh.template_version_id == current.id
    assert [fresh.defects.get().defect.code] == random.Random(fresh.seed).sample(pool, 1)
