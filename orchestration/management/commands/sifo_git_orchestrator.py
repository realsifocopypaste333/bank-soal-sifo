from django.core.management.base import BaseCommand, CommandError
from orchestration.git_orchestration import (
    OrchestrationError, initialize, status, sync_outboxes, snapshot_all_stores,
    add_coding_note, start_work, record_file_change, finish_work, restore_all_stores,
)
import time
from pathlib import Path

class Command(BaseCommand):
    help = "Operate SIFO's three-store SQLite-Git orchestration."
    def add_arguments(self, parser):
        parser.add_argument("action", choices=["init","check","status","sync","snapshot-all","restore","add-note","start-work","record-file","finish-work","daemon"])
        parser.add_argument("--project", default="bank-soal-sifo")
        parser.add_argument("--title", default="")
        parser.add_argument("--body", default="")
        parser.add_argument("--root", default=".")
        parser.add_argument("--goal", default="")
        parser.add_argument("--session", default="")
        parser.add_argument("--path", default="")
        parser.add_argument("--operation", default="modified")
        parser.add_argument("--interval", type=int, default=15)
        parser.add_argument("--checkpoint", default="")
    def handle(self, *args, **o):
        try:
            action=o["action"]
            if action == "init":
                result = initialize()
            elif action in {"check", "status"}:
                result = status()
                if action == "check" and not result["healthy"]:
                    raise OrchestrationError("One or more stores failed validation.")
            elif action=="sync": result=sync_outboxes()
            elif action=="snapshot-all": result=snapshot_all_stores()
            elif action=="restore":
                if not o["checkpoint"]: raise OrchestrationError("--checkpoint is required")
                result=restore_all_stores(o["checkpoint"])
            elif action=="add-note": result=add_coding_note(o["project"],o["title"],o["body"])
            elif action=="start-work": result=start_work(o["root"],o["goal"])
            elif action=="record-file": result=record_file_change(o["session"],o["path"],o["operation"])
            elif action=="finish-work": result=finish_work(o["session"])
            else:
                if not 3 <= o["interval"] <= 300: raise OrchestrationError("interval must be 3..300 seconds")
                from orchestration.git_orchestration import initialize_stores_only, status
                initialize_stores_only()
                if not status()["healthy"]:
                    raise OrchestrationError("Orchestration stores are not healthy; run the explicit init/check steps.")
                last_snapshot = time.monotonic()
                while True:
                    sync_outboxes()
                    if time.monotonic() - last_snapshot >= 900:
                        snapshot_all_stores()
                        last_snapshot = time.monotonic()
                    time.sleep(o["interval"])
                return
            self.stdout.write(str(result))
        except (OrchestrationError, OSError, ValueError) as exc:
            raise CommandError(str(exc)) from exc
