import copy
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from import_tasks import PRIORITY
from task_projection import ASSIGNMENT_FIELDS, iso, plan_projection
from task_projection_live import (
    RejectRedirects,
    apply_approved_backlog_task,
    live_inspection,
    tasks_lookup,
)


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
                    "create_if_missing": True,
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
                    **dict.fromkeys(ASSIGNMENT_FIELDS),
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
                **dict.fromkeys(ASSIGNMENT_FIELDS),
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
        self.assertFalse(any(field in action["body"] for field in ASSIGNMENT_FIELDS))
        self.assertNotRegex(
            json.dumps(result), "Raw fixture|unverified-host|example.test"
        )
        self.apply_to_fixture(action)
        self.assertEqual(self.card["kvLabels"]["unrelated"], "preserved")
        self.assertEqual(self.plan()["counts"]["unchanged"], 1)
        self.assertEqual(self.plan()["actions"], [])
        self.bundle["canonical"]["as_of"] = iso(NOW + timedelta(seconds=5))
        later = plan_projection(self.bundle, NOW + timedelta(seconds=5), PRIORITY)
        self.assertEqual(later["counts"]["unchanged"], 1)
        self.assertEqual(later["actions"], [])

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

    def test_missing_card_requires_explicit_reconciliation_of_legacy_inventory(self):
        policy = self.bundle["scope"]["tasks"][0]
        del policy["legacy_issue_id"]
        del policy["create_if_missing"]
        self.bundle["paperclip"]["issues"].clear()
        result = self.plan()
        self.assertEqual(result["counts"]["legacy_inventory_unverified"], 1)
        self.assertEqual(result["actions"], [])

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


class LiveInspectionTest(unittest.TestCase):
    def setUp(self):
        self.bundle = fixture()
        self.scope = self.bundle["scope"]
        self.root = f"/api/companies/{COMPANY}"
        self.requests = []
        self.expect = {"x-paperclip-has-more": "false"}

    def read_board(self, route):
        self.requests.append(route)
        path = urlsplit(route).path
        board = self.bundle["paperclip"]
        if path == f"/api/projects/{PROJECT}":
            return board["projects"][0], {}
        if path == f"/api/issues/{ISSUE}":
            return board["issues"][0], {}
        self.assertEqual(path, f"{self.root}/issues")
        key, match = parse_qs(urlsplit(route).query)["kvLabel"][0].split("=")
        return [
            row for row in board["issues"] if row["kvLabels"].get(key) == match
        ], self.expect

    def inspect(self):
        lookup = Mock(return_value=self.bundle["canonical"])
        result = live_inspection(
            self.scope, lookup, self.read_board, lambda: NOW, PRIORITY
        )
        lookup.assert_called_once_with([NUMBER])
        return result

    def apply(self, submit, number=NUMBER):
        return apply_approved_backlog_task(
            number,
            self.scope,
            Mock(return_value=self.bundle["canonical"]),
            self.read_board,
            lambda: NOW,
            PRIORITY,
            submit,
        )

    def test_live_read_uses_exact_number_uuid_and_legacy_id(self):
        card = self.bundle["paperclip"]["issues"][0]
        card["identifier"] = "ABC-123"
        result = self.inspect()
        self.assertEqual(
            result["reconciliation"],
            [
                {
                    "task": NUMBER,
                    "canonical_status": "blocked",
                    "paperclip": {
                        "issue": "ABC-123",
                        "status": "backlog",
                        "status_matches": False,
                    },
                }
            ],
        )
        (action,) = result["actions"]
        self.assertEqual(
            (action["method"], action["body"]["status"]), ("PATCH", "blocked")
        )
        self.assertTrue(any("empire-task%3D" in path for path in self.requests))
        self.assertTrue(any("empire-task-uuid%3D" in path for path in self.requests))
        self.assertIn(f"/api/issues/{ISSUE}", self.requests)

    def test_matched_assigned_board_card_is_visible_but_ineligible_for_writes(self):
        card = self.bundle["paperclip"]["issues"][0]
        card.update(identifier="ABC-123", status="blocked", assigneeAgentId=OTHER)
        result = self.inspect()
        self.assertTrue(result["reconciliation"][0]["paperclip"]["status_matches"])
        self.assertEqual(result["counts"]["paperclip_execution_or_assignment"], 1)
        self.assertEqual(result["actions"], [])
        card["status"] = "in_review"
        view = self.inspect()["reconciliation"][0]["paperclip"]
        self.assertEqual(view["status"], "in_review")
        self.assertFalse(view["status_matches"])

    def test_ambiguous_matches_never_claim_a_board_card_or_send_a_write(self):
        original = self.bundle["paperclip"]["issues"][0]
        second = {**original, "id": OTHER, "identifier": "ABC-124"}
        original["identifier"] = "ABC-123"
        self.bundle["paperclip"]["issues"].append(second)
        result = self.inspect()
        self.assertIsNone(result["reconciliation"][0]["paperclip"])
        self.assertNotRegex(json.dumps(result), "ABC-123|ABC-124")
        self.assertEqual(result["counts"]["identity_collision"], 1)
        self.assertEqual(result["actions"], [])

    def test_live_read_never_fetches_out_of_scope_card(self):
        self.bundle["canonical"]["items"][0]["task"]["tags"] = ["client"]
        result = self.inspect()
        self.assertEqual(self.requests, [])
        self.assertEqual(result["counts"]["excluded"], 1)
        self.assertEqual(result["reconciliation"], [{"task": NUMBER}])

    def test_live_scope_rejects_repeated_identity_before_reading(self):
        first = self.scope["tasks"][0]
        second = {**first, "number": NUMBER + 1}
        self.scope["tasks"].append(second)
        lookup = Mock()
        with self.assertRaisesRegex(ValueError, "repeated task UUIDs"):
            live_inspection(self.scope, lookup, self.read_board, lambda: NOW, PRIORITY)
        second["id"] = OTHER
        with self.assertRaisesRegex(ValueError, "repeated legacy issue UUIDs"):
            live_inspection(self.scope, lookup, self.read_board, lambda: NOW, PRIORITY)
        lookup.assert_not_called()
        self.assertEqual(self.requests, [])

    def test_board_reads_over_the_freshness_window_never_call_writer(self):
        self.bundle["canonical"]["as_of"] = iso(NOW + timedelta(minutes=3))
        clock = Mock(side_effect=[NOW, NOW + timedelta(minutes=3)])
        submit = Mock()
        with self.assertRaisesRegex(ValueError, "snapshot stale"):
            apply_approved_backlog_task(
                NUMBER,
                self.scope,
                Mock(return_value=self.bundle["canonical"]),
                self.read_board,
                clock,
                PRIORITY,
                submit,
            )
        submit.assert_not_called()

    def test_live_read_requires_complete_pages_and_task_lookup(self):
        self.expect = {"x-paperclip-has-more": "true"}
        with self.assertRaisesRegex(ValueError, "cursor did not advance"):
            self.inspect()
        self.bundle["canonical"]["items"].clear()
        with self.assertRaisesRegex(ValueError, "lookup did not account"):
            self.inspect()

    def test_tasks_reader_uses_get_and_does_not_follow_or_print_redirect(self):
        with patch("task_projection_live.build_opener") as factory:
            conn = factory.return_value
            conn.open.side_effect = HTTPError(
                "https://example.test", 302, "fixture redirect", {}, None
            )
            with self.assertRaisesRegex(ValueError, r"^GET returned HTTP 302$"):
                tasks_lookup([NUMBER, NUMBER + 1], "fixture-credential")
            request = conn.open.call_args.args[0]
            self.assertEqual(request.get_method(), "GET")
            # the Tasks API answers 401 to a channel it does not know, such as "dashboard"
            self.assertEqual(request.get_header("X-empire-channel"), "cli")
            self.assertEqual(
                parse_qs(urlsplit(request.full_url).query),
                {"numbers": [str(NUMBER), str(NUMBER + 1)]},
            )
            conn.open.assert_called_once()
            redirects = next(
                handler
                for handler in factory.call_args.args
                if isinstance(handler, RejectRedirects)
            )
            self.assertIsNone(
                redirects.redirect_request(
                    request, None, 302, "", {}, "https://elsewhere.test"
                )
            )

    def test_status_patch_never_calls_a_writer(self):
        submit = Mock()
        with self.assertRaisesRegex(ValueError, "atomic write guard"):
            self.apply(submit)
        submit.assert_not_called()

    def test_scope_and_current_state_are_checked_before_the_writer(self):
        submit = Mock()
        with self.assertRaisesRegex(ValueError, "outside approved scope"):
            self.apply(submit, NUMBER + 1)
        self.assertEqual(self.requests, [])
        self.bundle["paperclip"]["issues"][0]["checkoutRunId"] = "fixture-active-run"
        self.assertIsNone(self.apply(submit))
        card = self.bundle["paperclip"]["issues"][0]
        card["checkoutRunId"] = None
        del card["claimLeaseExpiresAt"]
        self.assertIsNone(self.apply(submit))
        self.assertEqual(
            self.inspect()["counts"]["paperclip_execution_or_assignment"], 1
        )
        self.bundle["canonical"]["as_of"] = iso(NOW - timedelta(minutes=3))
        with self.assertRaisesRegex(ValueError, "snapshot stale"):
            self.apply(submit)
        submit.assert_not_called()

    def test_unverified_project_and_non_backlog_create_never_call_writer(self):
        submit = Mock()
        del self.scope["tasks"][0]["legacy_issue_id"]
        self.bundle["paperclip"]["issues"].clear()
        with self.assertRaisesRegex(ValueError, "unassigned backlog"):
            self.apply(submit)
        self.bundle["canonical"]["items"][0]["task"]["status"] = "todo"
        del self.scope["tasks"][0]["project_id"]
        self.assertIsNone(self.apply(submit))
        submit.assert_not_called()

    def test_creation_reads_only_the_approved_project_and_rejects_wrong_company(self):
        del self.scope["tasks"][0]["legacy_issue_id"]
        self.bundle["paperclip"]["issues"].clear()
        self.bundle["canonical"]["items"][0]["task"]["status"] = "todo"
        self.bundle["paperclip"]["projects"][0]["companyId"] = OTHER
        submit = Mock()
        with self.assertRaisesRegex(ValueError, "project outside approved identity"):
            self.apply(submit)
        self.assertEqual(self.requests, [f"/api/projects/{PROJECT}"])
        submit.assert_not_called()

    def test_same_create_request_results_in_one_card_and_second_read_has_no_action(
        self,
    ):
        del self.scope["tasks"][0]["legacy_issue_id"]
        board = self.bundle["paperclip"]
        board["issues"].clear()
        self.bundle["canonical"]["items"][0]["task"]["status"] = "todo"
        ledger = {}

        def submit(path, body):
            self.assertEqual(path, f"{self.root}/issues")
            key = body["idempotencyKey"]
            if key not in ledger:
                row = {
                    **body,
                    "id": ISSUE,
                    "companyId": COMPANY,
                    **dict.fromkeys(ASSIGNMENT_FIELDS),
                }
                ledger[key] = row
                raise TimeoutError("fixture: reply lost before the card is visible")
            return ledger[key]

        with self.assertRaises(TimeoutError):
            self.apply(submit)
        self.assertEqual(self.apply(submit), ISSUE)
        board["issues"].extend(ledger.values())
        self.assertIsNone(self.apply(submit))
        self.assertEqual(len(board["issues"]), 1)
        self.assertEqual(len(ledger), 1)
        self.assertEqual(self.inspect()["actions"], [])
        self.assertEqual(self.inspect()["counts"]["unchanged"], 1)

    def test_create_replayed_as_a_different_task_stops_for_reconciliation(self):
        del self.scope["tasks"][0]["legacy_issue_id"]
        self.bundle["paperclip"]["issues"].clear()
        self.bundle["canonical"]["items"][0]["task"]["status"] = "todo"
        (action,) = self.inspect()["actions"]
        wrong = {
            **action["body"],
            "id": ISSUE,
            "companyId": COMPANY,
            **dict.fromkeys(ASSIGNMENT_FIELDS),
        }
        wrong["kvLabels"] = {"empire-task-uuid": OTHER}
        with self.assertRaisesRegex(ValueError, "owner reconciliation"):
            self.apply(Mock(return_value=wrong))


if __name__ == "__main__":
    unittest.main()
