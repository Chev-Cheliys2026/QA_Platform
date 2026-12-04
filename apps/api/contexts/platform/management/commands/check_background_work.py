import json

from django.core.management.base import BaseCommand, CommandError

from contexts.platform.operations import background_work_status


class Command(BaseCommand):
    help = "Report overdue background work without contacting the task broker."

    def handle(self, *args: object, **options: object) -> None:
        status = background_work_status()
        self.stdout.write(json.dumps(status, separators=(",", ":")))
        if any(queue["overdue_count"] for queue in status.values()):
            raise CommandError("Background work is overdue.")
