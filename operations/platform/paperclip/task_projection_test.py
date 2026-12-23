import copy
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

from import_tasks import PRIORITY
from task_projection import EXECUTION_FIELDS, iso, plan_projection


COMPANY = "10000000-0000-4000-8000-000000000001"
TASK = "20000000-0000-4000-8000-000000000002"
ISSUE = "30000000-0000-4000-8000-000000000003"
OTHER = "40000000-0000-4000-8000-000000000004"
PROJECT = "50000000-0000-4000-8000-000000000005"
NOW = datetime(2026, 12, 23, 14, 0, tzinfo=UTC)
NUMBER = 901


def fixture(now=NOW):
    return {
        "scope": {
            "company_id": COMPANY,
            "workspace": "fixture",
            "tasks": [
                {
                    "id": TASK,
                    "number": NUMBER,
                    "title": "Approved fixture",
                    "legacy_issue_id": ISSUE,
                    "project_id": PROJECT,
                }
            ],
        },
        "canonical": {
            "workspace": "fixture",
            "complete": True,
            "as_of": iso(now),
            "items": [
                {
                    "number": NUMBER,
                    "outcome": "found",
                    "blocked_by": [913],
                    "dependencies_truncated": False,
                    "task": {
                        "id": TASK,
                        "number": NUMBER,
                        "status": "blocked",
                        "priority": 1,
                        "version": 2,
                        "updated_at": iso(now - timedelta(seconds=5)),
                        "tags": [],
                        "title": "Raw fixture title",
                        "description": "Raw fixture description",
                        "external_url": "https://example.test/private?secret=example",
                    },
                    "execution": {"status": "running", "host": "unverified-host"},
                }
            ],
        },
        "paperclip": {
            "company_id": COMPANY,
            "complete": True,
            "as_of": iso(now),
            "projects": [{"id": PROJECT, "companyId": COMPANY}],
            "issues": [
                {
                    "id": ISSUE,
                    "companyId": COMPANY,
                    "title": "Old fixture title",
                    "status": "backlog",
                    "kvLabels": {"empire-task": str(NUMBER), "unrelated": "preserved"},
                    **dict.fromkeys(EXECUTION_FIELDS),
                }
            ],
        },
    }


def staged_flow(now=NOW):
    seen = iso(now - timedelta(seconds=5))
    stages = [
        {
            "stage": "start",
            "state": "complete",
            "source": "loop_runs",
            "last_observed": seen,
        },
        {
            "stage": "session",
            "state": "running",
            "source": "sessions",
            "last_observed": seen,
            "evidence": [{"ref": "https://claude.ai/code/session_test123"}],
        },
        {
            "stage": "pull_request",
            "state": "complete",
            "source": "pull_requests",
            "last_observed": seen,
        },
        {"stage": "ci", "state": "waiting", "source": "ci", "last_observed": seen},
        {
            "stage": "review",
            "state": "waiting",
            "source": "reviews",
            "last_observed": seen,
        },
        {
            "stage": "merge",
            "state": "waiting",
            "source": "pull_requests",
            "last_observed": seen,
        },
    ]
    return {
        "workspace": "fixture",
        "task": NUMBER,
        "response": {
            "schema": "solo-empire.task-flow.v1",
            "generated_at": iso(now),
            "sources": {
                key: {"available": True, "observed_at": seen}
                for key in (
                    "tasks",
                    "loop_runs",
                    "sessions",
                    "pull_requests",
                    "ci",
                    "reviews",
                )
            },
            "tasks": [
                {
                    "task": NUMBER,
                    "task_status": "blocked",
                    "stages": stages,
                    "run_id": "fixture-run",
                    "session_id": "fixture-session",
                    "pr": "https://github.com/example/fixture/pull/1",
                }
            ],
        },
    }


class ProjectionTest(unittest.TestCase):
    def setUp(self):
        self.bundle = fixture()
        self.task = self.bundle["canonical"]["items"][0]["task"]
        self.card = self.bundle["paperclip"]["issues"][0]

    def plan(self):
        return plan_projection(self.bundle, NOW, PRIORITY)

    def apply_to_fixture(self, action):
        if action["method"] == "POST":
            self.card = {
                "id": ISSUE,
                "companyId": COMPANY,
                **dict.fromkeys(EXECUTION_FIELDS),
            }
            self.bundle["paperclip"]["issues"].append(self.card)
        body = copy.deepcopy(action["body"])
        labels = body.pop("kvLabels", {})
        self.card.setdefault("kvLabels", {}).update(labels)
        self.card.update(body)

    def test_adopt_blocked_card_and_redact_input_on_replay(self):
        result = self.plan()
        self.assertEqual(result["counts"]["adopt"], 1)
        self.assertEqual(result["canonical_statuses"], {"blocked": 1})
        (action,) = result["actions"]
        self.assertEqual(
            (action["method"], action["path"]), ("PATCH", f"/api/issues/{ISSUE}")
        )
        self.assertEqual(action["body"]["status"], "blocked")
        self.assertIn("(1 outside scope)", action["body"]["description"])
        self.assertIn(
            "Execution, run, session and PR: unknown", action["body"]["description"]
        )
        self.assertFalse(any(field in action["body"] for field in EXECUTION_FIELDS))
        self.assertNotRegex(
            json.dumps(result), "Raw fixture|unverified-host|example.test"
        )
        self.apply_to_fixture(action)
        self.assertEqual(self.card["kvLabels"]["unrelated"], "preserved")
        self.assertEqual(self.plan()["counts"]["unchanged"], 1)
        self.assertEqual(self.plan()["actions"], [])

    def test_missing_card_create_then_replay_uses_stable_uuid(self):
        self.bundle["scope"]["tasks"][0].pop("legacy_issue_id")
        self.bundle["paperclip"]["issues"].clear()
        (action,) = self.plan()["actions"]
        self.assertEqual(action["method"], "POST")
        self.assertEqual(action["body"]["projectId"], PROJECT)
        self.assertEqual(action["body"]["kvLabels"]["empire-task-uuid"], TASK)
        self.apply_to_fixture(action)
        self.assertEqual(self.plan()["actions"], [])
        self.assertEqual(len(self.bundle["paperclip"]["issues"]), 1)

    def test_missing_card_waits_for_verified_project(self):
        self.bundle["scope"]["tasks"][0].pop("legacy_issue_id")
        self.bundle["paperclip"]["issues"].clear()
        self.bundle["paperclip"]["projects"].clear()
        self.assertEqual(self.plan()["counts"]["project_unverified"], 1)
        self.assertEqual(self.plan()["actions"], [])

    def test_older_task_version_or_snapshot_does_not_overwrite(self):
        self.apply_to_fixture(self.plan()["actions"][0])
        self.task["version"] = 1
        self.assertEqual(self.plan()["counts"]["out_of_order"], 1)
        self.task["version"] = 3
        self.bundle["canonical"]["as_of"] = iso(NOW - timedelta(seconds=1))
        self.assertEqual(self.plan()["counts"]["out_of_order"], 1)

    def test_terminal_transition_preserves_existing_card(self):
        self.apply_to_fixture(self.plan()["actions"][0])
        self.task.update(status="done", version=3)
        (action,) = self.plan()["actions"]
        self.assertEqual(action["path"], f"/api/issues/{ISSUE}")
        self.assertEqual(action["body"]["status"], "done")

    def test_explicit_adoption_and_no_title_match(self):
        self.bundle["scope"]["tasks"][0].pop("legacy_issue_id")
        self.card["title"] = "Approved fixture"
        self.assertEqual(self.plan()["counts"]["legacy_issue_unverified"], 1)
        self.assertEqual(self.plan()["actions"], [])
        self.card["kvLabels"].clear()
        self.card["description"] = (
            f"สำเนาจาก Solo Empire งาน #{NUMBER} (สถานะตอนนำเข้า: todo)"
        )
        self.assertEqual(self.plan()["counts"]["identity_conflict"], 1)
        self.assertEqual(self.plan()["actions"], [])

    def test_conflicts_quarantined_by_number_or_uuid(self):
        other = dict(
            self.card,
            id=OTHER,
            kvLabels={"empire-task": str(NUMBER + 1), "empire-task-uuid": TASK},
        )
        self.bundle["paperclip"]["issues"].append(other)
        self.assertEqual(self.plan()["counts"]["identity_collision"], 1)
        self.assertEqual(self.plan()["actions"], [])

    def test_active_or_unknown_assignment_never_reassigned(self):
        self.card["executionRunId"] = OTHER
        self.assertEqual(self.plan()["counts"]["paperclip_execution_or_assignment"], 1)
        self.card.pop("executionRunId")
        self.assertEqual(self.plan()["counts"]["paperclip_execution_or_assignment"], 1)
        self.card.update(executionRunId=None, claimHolderProfile="fixture")
        self.assertEqual(self.plan()["counts"]["paperclip_execution_or_assignment"], 1)
        self.assertEqual(self.plan()["actions"], [])

    def test_private_and_missing_source_do_not_change_board(self):
        self.task["tags"] = ["client"]
        self.assertEqual(self.plan()["counts"]["excluded"], 1)
        self.bundle["canonical"]["items"][0] = {
            "number": NUMBER,
            "outcome": "not_found",
        }
        self.assertEqual(self.plan()["counts"]["canonical_unavailable"], 1)
        self.assertEqual(self.plan()["actions"], [])

    def test_wrong_company_and_workspace_and_unfinished_inventory(self):
        self.card["companyId"] = OTHER
        with self.assertRaisesRegex(ValueError, "company mismatch"):
            self.plan()
        self.card["companyId"] = COMPANY
        self.bundle["canonical"]["workspace"] = "another"
        with self.assertRaisesRegex(ValueError, "workspace mismatch"):
            self.plan()
        self.bundle["canonical"]["workspace"] = "fixture"
        self.bundle["paperclip"]["complete"] = False
        with self.assertRaisesRegex(ValueError, "inventory incomplete"):
            self.plan()

    def test_stale_or_unavailable_snapshot_fails_closed(self):
        self.bundle["canonical"]["as_of"] = iso(NOW - timedelta(minutes=3))
        with self.assertRaisesRegex(ValueError, "snapshot stale"):
            self.plan()

    def test_read_model_correlates_session_pr_ci_and_review(self):
        self.bundle["flow"] = [staged_flow()]
        body = self.plan()["actions"][0]["body"]["description"]
        for part in (
            "Session: running",
            "fixture-run",
            "https://claude.ai/code/session_test123",
            "https://github.com/example/fixture/pull/1",
            "CI: waiting",
            "Review: waiting",
        ):
            self.assertIn(part, body)

    def test_stale_session_and_unavailable_review_are_explicit(self):
        flow = staged_flow()
        report = flow["response"]
        report["tasks"][0]["stages"][1]["last_observed"] = iso(NOW - timedelta(hours=1))
        report["sources"]["reviews"]["available"] = False
        self.bundle["flow"] = [flow]
        body = self.plan()["actions"][0]["body"]["description"]
        self.assertIn("Session: stale", body)
        self.assertIn("Review: unknown", body)
        self.assertNotIn("Session: running", body)

    def test_wrong_task_mismatched_status_and_foreign_source_do_not_join(self):
        flow = staged_flow()
        self.bundle["flow"] = [flow]
        row = flow["response"]["tasks"][0]
        row["task"] = NUMBER + 1
        self.assertNotIn(
            "fixture-run", self.plan()["actions"][0]["body"]["description"]
        )
        row["task"] = NUMBER
        row["task_status"] = "done"
        self.assertNotIn(
            "fixture-run", self.plan()["actions"][0]["body"]["description"]
        )
        row["task_status"] = "blocked"
        flow["workspace"] = "another"
        self.assertNotIn(
            "fixture-run", self.plan()["actions"][0]["body"]["description"]
        )

    def test_links_outside_known_routes_do_not_pass(self):
        flow = staged_flow()
        self.bundle["flow"] = [flow]
        row = flow["response"]["tasks"][0]
        row["pr"] = "https://github.com/example/fixture/pull/1?undisclosed=value"
        row["stages"][1]["evidence"][0]["ref"] = "https://unknown.test/private"
        body = self.plan()["actions"][0]["body"]["description"]
        self.assertNotRegex(body, "undisclosed|unknown.test")

    def test_cli_regression_and_fixture_entry_point(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "input.json"
            script = Path(__file__).with_name("import_tasks.py")
            path.write_text(json.dumps(fixture(datetime.now(UTC))), encoding="utf-8")
            run = subprocess.run(
                [sys.executable, str(script), "--plan-projection", str(path)],
                capture_output=True,
                text=True,
                timeout=5,
                check=True,
            )
            self.assertEqual(json.loads(run.stdout)["counts"]["adopt"], 1)
            path.write_text("[]", encoding="utf-8")
            run = subprocess.run(
                [sys.executable, str(script), str(path), "--dry-run"],
                capture_output=True,
                text=True,
                timeout=5,
                check=True,
            )
            self.assertIn("would copy 0 tasks", run.stdout)


if __name__ == "__main__":
    unittest.main()
