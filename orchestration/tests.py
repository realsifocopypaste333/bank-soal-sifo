import tempfile
from pathlib import Path
from unittest.mock import patch
from django.test import SimpleTestCase
from orchestration import git_orchestration as go

class ThreeStoreOrchestrationTests(SimpleTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.patches = [
            patch.object(go, "ROOT", root / "vaults"),
            patch.object(go, "DB_ROOT", root / "vaults" / "orchestration"),
            patch.object(go, "MAIN_DB", root / "vaults" / "orchestration" / "main.sqlite3"),
            patch.object(go, "CODING_DB", root / "vaults" / "orchestration" / "coding.sqlite3"),
            patch.object(go, "WORKING_DB", root / "vaults" / "orchestration" / "working.sqlite3"),
            patch.object(go, "MAIN_GIT", root / "vaults" / "main-orchestration"),
            patch.object(go, "CODING_GIT", root / "vaults" / "coding-orchestration"),
            patch.object(go, "WORKING_GIT", root / "vaults" / "working-coding"),
        ]
        for item in self.patches: item.start()
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        for item in reversed(self.patches): item.stop()
        self.tmp.cleanup()

    def test_initializes_exactly_three_independent_stores(self):
        result = go.initialize()
        self.assertTrue(result["healthy"])
        self.assertEqual(set(result["stores"]), {"main", "coding", "working"})
        self.assertTrue(all(item["initialized"] for item in result["git_vaults"].values()))

    def test_outbox_delivery_is_idempotent(self):
        go.initialize()
        note = go.add_coding_note("tests", "Retry safety", "same UUID must not duplicate ledger events")
        self.assertTrue(note["note_id"])
        self.assertEqual(go.sync_outboxes(), {"coding": 0, "working": 0})
        with go._db(go.MAIN_DB) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM events WHERE event_type='coding_note.created'").fetchone()[0], 1)

    def test_work_file_path_cannot_escape_project_root(self):
        go.initialize()
        root = Path(self.tmp.name) / "project"
        root.mkdir()
        session = go.start_work(str(root), "security test")
        with self.assertRaises(go.OrchestrationError):
            go.record_file_change(session["session_id"], "../outside.txt")


    def test_status_never_silently_recreates_a_missing_store(self):
        go.initialize()
        go.CODING_DB.unlink()
        result = go.status()
        self.assertFalse(result["healthy"])
        self.assertFalse(result["stores"]["coding"]["exists"])
        self.assertFalse(go.CODING_DB.exists())
        with self.assertRaises(go.OrchestrationError):
            go.sync_outboxes()
        self.assertFalse(go.CODING_DB.exists())
