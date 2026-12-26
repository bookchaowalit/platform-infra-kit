"""Plan a one-way Solo Empire issue projection from isolated snapshots."""

import json
import re
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from uuid import UUID

STATUSES = {
    "todo": "backlog",
    "in_progress": "in_progress",
    "blocked": "blocked",
    "done": "done",
    "cancelled": "cancelled",
}
PAPERCLIP_STATUSES = {*STATUSES.values(), "todo", "in_review"}
STATES = {
    "not_started",
    "ready",
    "running",
    "waiting",
    "failed",
    "skipped",
    "complete",
    "unknown",
}
PRIVATE_TAGS = {"client", "company", "confidential", "private", "restricted"}


def tagged_private(tags):
    """Does one of the tags keep the task out of Paperclip, however it is written?"""
    return any(str(tag).strip().casefold() in PRIVATE_TAGS for tag in tags or [])


ASSIGNMENT_FIELDS = (
    "assigneeAgentId",
    "assigneeUserId",
    "checkoutRunId",
    "executionRunId",
    "claimHolderAgentId",
    "claimHolderUserId",
    "claimHolderProfile",
    "claimLeaseExpiresAt",
)
FLOW_STAGES = (
    ("start", "loop_runs", "Start"),
    ("session", "sessions", "Session"),
    ("pull_request", "pull_requests", "Pull request"),
    ("ci", "ci", "CI"),
    ("review", "reviews", "Review"),
    ("merge", "pull_requests", "Merge"),
)
MAX_AGE = timedelta(minutes=2)
PR_URL = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/pull/[1-9][0-9]*", re.ASCII)
SESSION_URL = re.compile(r"https://claude\.ai/code/session_[a-zA-Z0-9]+")
SAFE_ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,95}")
ISSUE_IDENTIFIER = re.compile(r"[A-Za-z0-9-]{1,50}-[1-9][0-9]{0,18}", re.ASCII)
VERSION = re.compile(r"[1-9][0-9]{0,18}")
IMPORT_MARKER = re.compile(
    r"^สำเนาจาก Solo Empire งาน #([1-9][0-9]*) \(สถานะตอนนำเข้า:", re.MULTILINE
)


class ProjectionError(ValueError):
    """A safe message about a fixture rejected by the planner."""


def timestamp(value):
    if not isinstance(value, str) or "T" not in value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
        return parsed.astimezone(UTC) if parsed.tzinfo is not None else None
    except (ValueError, OverflowError):
        return None


def iso(value):
    return value.isoformat().replace("+00:00", "Z")


def fresh(observed, now):
    return observed is not None and timedelta(0) <= now - observed <= MAX_AGE


def matches(pattern, value):
    return value if isinstance(value, str) and pattern.fullmatch(value) else None


def canonical_uuid(value):
    try:
        return str(UUID(value)) == value
    except (TypeError, AttributeError, ValueError):
        return False


def require(condition, reason):
    if not condition:
        raise ProjectionError(reason)


def index_issues(issues, company_id):
    by_number, by_uuid = defaultdict(list), defaultdict(list)
    seen = set()
    for issue in issues:
        issue_id = issue.get("id")
        require(issue.get("companyId") == company_id, "Paperclip company mismatch")
        require(
            canonical_uuid(issue_id) and issue_id not in seen,
            "invalid or repeated issue ID",
        )
        seen.add(issue_id)
        labels = issue.get("kvLabels") or {}
        if "empire-task" in labels:
            by_number[labels["empire-task"]].append(issue)
        if marker := IMPORT_MARKER.search(issue.get("description") or ""):
            by_number[marker.group(1)].append(issue)
        if "empire-task-uuid" in labels:
            by_uuid[labels["empire-task-uuid"]].append(issue)
    return by_number, by_uuid


def resolve_issue(number, task_id, policy, indexed):
    by_number, by_uuid = indexed
    candidates = {i["id"]: i for i in by_number[str(number)] + by_uuid[task_id]}
    if len(candidates) > 1:
        return None, "identity_collision"
    if not candidates:
        if policy.get("legacy_issue_id"):
            return None, "legacy_issue_missing"
        return None, None
    issue = next(iter(candidates.values()))
    if policy.get("legacy_issue_id") not in (None, issue["id"]):
        return None, "identity_conflict"
    labels = issue.get("kvLabels") or {}
    if labels.get("empire-task") != str(number):
        return None, "identity_conflict"
    if "empire-task-uuid" not in labels:
        if issue["id"] != policy.get("legacy_issue_id"):
            return None, "legacy_issue_unverified"
    elif labels["empire-task-uuid"] != task_id:
        return None, "identity_conflict"
    return issue, None


def assignment_clear(issue):
    return all(field in issue and issue[field] is None for field in ASSIGNMENT_FIELDS)


def source_ready(report, source, number, now):
    entry = report.get("sources", {}).get(source, {})
    return (
        entry.get("available") is True
        and entry.get("only_task", number) == number
        and fresh(timestamp(entry.get("observed_at")), now)
    )


def flow_lines(number, canonical_status, reports, now):
    report = reports.get(number, {})
    rows = report.get("tasks", [])
    if (
        report.get("schema") != "solo-empire.task-flow.v1"
        or not fresh(timestamp(report.get("generated_at")), now)
        or len(rows) != 1
        or rows[0].get("task") != number
        or rows[0].get("task_status") != canonical_status
        or not source_ready(report, "tasks", number, now)
    ):
        return [
            "Execution, run, session and PR: unknown (current correlated evidence unavailable)."
        ]
    row = rows[0]
    stages = {item["stage"]: item for item in row.get("stages", [])}
    lines = []
    for name, source, label in FLOW_STAGES:
        stage = stages.get(name, {})
        observed = timestamp(stage.get("last_observed"))
        state = stage.get("state")
        if (
            state not in STATES
            or stage.get("source") != source
            or not source_ready(report, source, number, now)
        ):
            state = "unknown"
        if state == "running" and not fresh(observed, now):
            state = "stale" if observed is not None and observed <= now else "unknown"
        lines.append(f"{label}: {state}")
        if state == "unknown":
            continue
        if name == "start" and (run_id := matches(SAFE_ID, row.get("run_id"))):
            lines.append(f"Run ID: {run_id}")
        if name == "session":
            if session_id := matches(SAFE_ID, row.get("session_id")):
                lines.append(f"Session ID: {session_id}")
            if observed is not None and observed <= now:
                lines.append(f"Session last observed: {iso(observed)}")
            for evidence in stage.get("evidence", []):
                if url := matches(SESSION_URL, evidence.get("ref")):
                    lines.append(f"Session: {url}")
                    break
        if name == "pull_request" and (url := matches(PR_URL, row.get("pr"))):
            lines.append(f"PR link: {url}")
    return [*lines, "Provider, host, heartbeat, OpenBot thread and PR head: unknown."]


def projection_body(task, item, policy, scoped_numbers, reports, now, priorities):
    number = task["number"]
    blocked_by = item.get("blocked_by")
    blockers = "unknown"
    if isinstance(blocked_by, list) and item.get("dependencies_truncated") is False:
        shown = sorted(set(blocked_by) & scoped_numbers)
        blockers = ", ".join(f"#{n}" for n in shown) or "none"
        if hidden := len(set(blocked_by) - scoped_numbers):
            blockers = f"{blockers if shown else ''} ({hidden} outside scope)".strip()
    description = [
        f"Source: Solo Empire Tasks API #{number}",
        f"Canonical status: {task['status']}",
        f"Canonical updated: {iso(timestamp(task['updated_at']))}",
        f"Blocking tasks: {blockers}",
        "Paperclip shows a copy. Changes go through Solo Empire Tasks API.",
        *flow_lines(number, task["status"], reports, now),
    ]
    return {
        "title": policy["title"],
        "description": "\n\n".join(description),
        "status": STATUSES[task["status"]],
        "priority": priorities[task.get("priority") or 3],
        "kvLabels": {
            "empire-task": str(number),
            "empire-task-uuid": task["id"],
            "empire-version": str(task["version"]),
        },
    }


def plan_projection(bundle, now, priorities):
    scope = bundle["scope"]
    canonical = bundle["canonical"]
    board = bundle["paperclip"]
    company = scope["company_id"]
    require(canonical_uuid(company), "invalid Paperclip company ID")
    require(
        scope["workspace"] and canonical["workspace"] == scope["workspace"],
        "Tasks workspace mismatch",
    )
    require(
        board["company_id"] == company and board["complete"] is True,
        "Paperclip inventory incomplete or out of scope",
    )
    require(canonical["complete"] is True, "Tasks inventory incomplete")
    observed = timestamp(canonical.get("as_of"))
    require(
        fresh(observed, now) and fresh(timestamp(board.get("as_of")), now),
        "snapshot stale or unavailable",
    )
    require(
        len(board["issues"]) <= 2000 and len(canonical["items"]) <= 2000,
        "snapshot exceeds limit",
    )
    require(len(scope["tasks"]) <= 2000, "scope exceeds limit")
    projects = set()
    for project in board.get("projects", []):
        project_id = project.get("id")
        require(
            canonical_uuid(project_id) and project.get("companyId") == company,
            "invalid Paperclip project",
        )
        projects.add(project_id)

    allowed, canonical_rows = {}, {}
    for policy in scope["tasks"]:
        number = policy["number"]
        require(
            type(number) is int and number > 0 and number not in allowed,
            "invalid or repeated scope number",
        )
        title = policy["title"]
        require(
            isinstance(title, str)
            and 0 < len(title.strip()) <= 140
            and title.isprintable(),
            "invalid approved title",
        )
        require(
            canonical_uuid(policy["id"])
            and all(policy["id"] != other["id"] for other in allowed.values()),
            "invalid or repeated scope task UUID",
        )
        allowed[number] = policy
    for item in canonical["items"]:
        number = item["number"]
        require(
            type(number) is int and number > 0 and number not in canonical_rows,
            "invalid or repeated canonical number",
        )
        canonical_rows[number] = item

    reports = {}
    for report in bundle.get("flow", []):
        if report.get("workspace") == scope["workspace"]:
            number = report.get("task")
            require(
                type(number) is int and number not in reports,
                "invalid or repeated flow report",
            )
            reports[number] = report["response"]
    indexed = index_issues(board["issues"], company)
    scoped_numbers = set(allowed)
    actions, skipped, counts, statuses = [], [], Counter(), Counter()
    reconciliation = []
    counts["excluded"] = len(canonical_rows.keys() - allowed.keys())
    for number, policy in sorted(allowed.items()):
        comparison = {"task": number}
        reconciliation.append(comparison)
        item = canonical_rows.get(number, {})
        task = item.get("task", {})
        reason = None
        if item.get("outcome") != "found":
            reason = "canonical_unavailable"
        elif task.get("id") != policy["id"] or task.get("number") != number:
            reason = "canonical_identity_conflict"
        elif (
            task.get("archived_at")
            or not isinstance(task.get("tags"), list)
            or tagged_private(task["tags"])
        ):
            reason = "excluded"
        elif (
            type(task.get("version")) is not int
            or task["version"] < 1
            or task.get("status") not in STATUSES
            or task.get("priority") not in (*priorities, None)
            or (updated := timestamp(task.get("updated_at"))) is None
            or updated > observed
        ):
            reason = "canonical_version_status_or_time_invalid"
        if reason:
            counts[reason] += 1
            skipped.append({"task": number, "reason": reason})
            continue
        statuses[task["status"]] += 1
        comparison.update(canonical_status=task["status"], paperclip=None)
        issue, reason = resolve_issue(number, task["id"], policy, indexed)
        if issue is not None:
            board_status = issue.get("status")
            if board_status not in PAPERCLIP_STATUSES:
                board_status = None
            comparison["paperclip"] = {
                "issue": matches(ISSUE_IDENTIFIER, issue.get("identifier")),
                "status": board_status,
                "status_matches": (
                    board_status == STATUSES[task["status"]] if board_status else None
                ),
            }
            if not assignment_clear(issue):
                reason = "paperclip_execution_or_assignment"
        if reason:
            counts[reason] += 1
            skipped.append({"task": number, "reason": reason})
            continue
        body = projection_body(
            task, item, policy, scoped_numbers, reports, now, priorities
        )
        if issue is None:
            if policy.get("create_if_missing") is not True:
                counts["legacy_inventory_unverified"] += 1
                skipped.append(
                    {"task": number, "reason": "legacy_inventory_unverified"}
                )
                continue
            if policy.get("project_id") not in projects:
                counts["project_unverified"] += 1
                skipped.append({"task": number, "reason": "project_unverified"})
                continue
            body["projectId"] = policy["project_id"]
            body["kvLabels"]["empire-observed-at"] = iso(observed)
            counts["missing"] += 1
            actions.append(
                {
                    "task": number,
                    "method": "POST",
                    "path": f"/api/companies/{company}/issues",
                    "body": body,
                }
            )
            continue
        labels = issue["kvLabels"]
        if "empire-task-uuid" in labels:
            old_version = matches(VERSION, labels.get("empire-version"))
            old_observed = timestamp(labels.get("empire-observed-at"))
            if not old_version or old_observed is None:
                counts["invalid_previous_version"] += 1
                skipped.append({"task": number, "reason": "invalid_previous_version"})
                continue
            if int(old_version) > task["version"] or old_observed > observed:
                counts["out_of_order"] += 1
                skipped.append({"task": number, "reason": "out_of_order"})
                continue
        changes = {
            key: value
            for key, value in body.items()
            if key != "kvLabels" and issue.get(key) != value
        }
        if any(labels.get(key) != value for key, value in body["kvLabels"].items()):
            changes["kvLabels"] = body["kvLabels"]
        if not changes:
            counts["unchanged"] += 1
            continue
        changes["kvLabels"] = {**body["kvLabels"], "empire-observed-at": iso(observed)}
        counts["adopt" if "empire-task-uuid" not in labels else "drift"] += 1
        actions.append(
            {
                "task": number,
                "method": "PATCH",
                "path": f"/api/issues/{issue['id']}",
                "body": changes,
            }
        )
    return {
        "as_of": iso(observed),
        "counts": dict(counts),
        "canonical_statuses": dict(statuses),
        "reconciliation": reconciliation,
        "actions": actions,
        "skipped": skipped,
    }


def print_projection(path, priorities):
    try:
        with path.open("rb") as source:
            raw = source.read(4 * 1024 * 1024 + 1)
        require(len(raw) <= 4 * 1024 * 1024, "fixture exceeds 4 MiB")
        result = plan_projection(json.loads(raw), datetime.now(UTC), priorities)
    except ProjectionError as exc:
        raise SystemExit(f"projection unavailable: {exc}") from None
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        raise SystemExit(
            "projection unavailable: invalid or unreadable fixture"
        ) from None
    print(json.dumps(result, ensure_ascii=False, indent=2))
