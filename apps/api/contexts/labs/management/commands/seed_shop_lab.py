from typing import Any

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction

from contexts.labs.models import LabTemplate, LabTemplateVersion

SHOP_TEMPLATE = "019a8000-0000-7000-8000-000000000001"
LEGACY_VERSION = "019a8000-0000-7000-8000-000000000002"
CURRENT_VERSION = "019a8000-0000-7000-8000-000000000006"
PRACTICE_V1 = ("019a8000-0000-7000-8000-000000000512", "019a8000-0000-7000-8000-000000000522")
BOOKING_REFUNDS = "019a8000-0000-7000-8000-000000000552"
PRACTICE_V2 = "019a8000-0000-7000-8000-000000000531"


class Command(BaseCommand):
    help = "Publish the demo lab catalog while preserving existing sessions."

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        LabTemplate.objects.select_for_update().get_or_create(
            pk=SHOP_TEMPLATE,
            defaults={"slug": "shop-lab", "title_key": "lab.shop.title", "is_training": True},
        )
        versions = LabTemplateVersion.objects
        if not LabTemplate.objects.filter(slug="booking-lab").exists():
            call_command("loaddata", "fixtures/demo/labs_practice.json")
        if not versions.filter(pk=PRACTICE_V2).exists():
            versions.filter(pk__in=PRACTICE_V1).update(is_published=False)
            call_command("loaddata", "fixtures/demo/labs_practice_v2.json")
        if not versions.filter(pk=BOOKING_REFUNDS).exists():
            call_command("loaddata", "fixtures/demo/labs_booking_refunds.json")
        if versions.filter(pk=CURRENT_VERSION).exists():
            return
        if not versions.filter(pk=LEGACY_VERSION).exists():
            call_command("loaddata", "fixtures/demo/labs_s3.json")
        # Publication switches atomically. Historical build data stays pinned.
        versions.filter(pk=LEGACY_VERSION).update(is_published=False)
        call_command("loaddata", "fixtures/demo/labs_s6.json")
