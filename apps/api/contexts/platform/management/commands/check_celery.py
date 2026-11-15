from typing import Any

from django.core.management.base import BaseCommand, CommandError

from contexts.platform.tasks import healthcheck


class Command(BaseCommand):
    help = "Dispatch the non-sensitive Celery health task and wait for its result."

    def handle(self, *args: Any, **options: Any) -> None:
        result = healthcheck.delay().get(timeout=10)
        if result != {"status": "ok"}:
            raise CommandError("Celery health task returned an unexpected result")
        self.stdout.write(self.style.SUCCESS("Celery health task completed"))
