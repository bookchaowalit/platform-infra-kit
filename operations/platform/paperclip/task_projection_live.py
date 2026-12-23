"""Read live projection inputs without sending canonical content to Paperclip."""

import http.client
import json
import os
import ssl
from datetime import UTC, datetime
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import (
    HTTPSHandler,
    HTTPRedirectHandler,
    ProxyHandler,
    Request,
    build_opener,
)
from uuid import NAMESPACE_URL, uuid5

from task_projection import (
    PRIVATE_TAGS,
    ProjectionError,
    assignment_clear,
    canonical_uuid,
    iso,
    plan_projection,
    require,
)

TASKS_HOST = "gateway.bookchaowalit.com"
TASKS_BASE = "/v1/empire-platform/v1/tasks/lookup"
MAX_RESPONSE = 4 * 1024 * 1024
PAGE_SIZE = 50


def decode_response(response):
    raw = response.read(MAX_RESPONSE + 1)
    require(len(raw) <= MAX_RESPONSE, "response exceeded size limit")
    return json.loads(raw)


def request(connection, token, path):
    headers = {"Authorization": "Bearer " + token, "Accept": "application/json"}
    try:
        connection.request("GET", path, headers=headers)
        response = connection.getresponse()
        if not 200 <= response.status < 300:
            raise ProjectionError(f"GET returned HTTP {response.status}")
        return decode_response(response), {
            key.lower(): value for key, value in response.getheaders()
        }
    except (OSError, http.client.HTTPException, ValueError) as exc:
        if isinstance(exc, ProjectionError):
            raise
        raise ProjectionError("GET response unavailable") from None
    finally:
        connection.close()


class RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def tasks_lookup(numbers, token):
    query = urlencode([("numbers", number) for number in numbers])
    read = Request(
        f"https://{TASKS_HOST}{TASKS_BASE}?{query}",
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/json",
            "X-Empire-Channel": "dashboard",
            "X-Correlation-Id": "paperclip-task-projection",
        },
    )
    opener = build_opener(
        ProxyHandler({}),
        RejectRedirects(),
        HTTPSHandler(context=ssl.create_default_context()),
    )
    try:
        with opener.open(read, timeout=15) as response:
            return decode_response(response)
    except HTTPError as exc:
        exc.close()
        raise ProjectionError(f"GET returned HTTP {exc.code}") from None
    except (OSError, http.client.HTTPException, ValueError) as exc:
        if isinstance(exc, ProjectionError):
            raise
        raise ProjectionError("GET response unavailable") from None


def issue_pages(read, root, label):
    after = None
    for _ in range(40):
        params = {
            "kvLabel": label,
            "limit": PAGE_SIZE,
            "sortField": "id",
            "sortDir": "asc",
        }
        if after:
            params["afterId"] = after
        rows, headers = read(f"{root}/issues?{urlencode(params)}")
        require(
            isinstance(rows, list),
            "Paperclip issue collection returned an unexpected shape",
        )
        yield from rows
        more = headers.get("x-paperclip-has-more")
        require(
            more in ("true", "false"),
            "Paperclip did not confirm complete issue pagination",
        )
        if more == "false":
            return
        cursor = headers.get("x-paperclip-next-after-id")
        require(
            canonical_uuid(cursor) and (after is None or cursor > after),
            "Paperclip issue cursor did not advance",
        )
        after = cursor
    raise ProjectionError("Paperclip issue pagination exceeded the scope limit")


def eligible_identity(policy, item):
    task = item.get("task") or {}
    tags = task.get("tags")
    return (
        item.get("outcome") == "found"
        and task.get("id") == policy["id"]
        and task.get("number") == policy["number"]
        and not task.get("archived_at")
        and isinstance(tags, list)
        and not PRIVATE_TAGS.intersection(tags)
    )


def live_inspection(scope, lookup, read, now, priorities, flow=()):
    company = scope["company_id"]
    require(canonical_uuid(company), "invalid Paperclip company ID")
    policies = scope["tasks"]
    numbers = [policy["number"] for policy in policies]
    require(0 < len(numbers) <= 100, "live scope must name 1–100 tasks")
    require(
        all(type(n) is int and n > 0 for n in numbers)
        and len(set(numbers)) == len(numbers),
        "live task numbers must be distinct positive integers",
    )
    for policy in policies:
        require(canonical_uuid(policy["id"]), "invalid scope task UUID")
        legacy = policy.get("legacy_issue_id")
        require(legacy is None or canonical_uuid(legacy), "invalid legacy issue UUID")
        project_id = policy.get("project_id")
        require(
            project_id is None or canonical_uuid(project_id), "invalid project UUID"
        )
    task_ids = {policy["id"] for policy in policies}
    legacy_ids = [
        policy["legacy_issue_id"]
        for policy in policies
        if policy.get("legacy_issue_id")
    ]
    require(len(task_ids) == len(numbers), "live scope has repeated task UUIDs")
    require(
        len(set(legacy_ids)) == len(legacy_ids),
        "live scope has repeated legacy issue UUIDs",
    )
    board_started = now()
    canonical = lookup(numbers)
    require(isinstance(canonical.get("items"), list), "unexpected Tasks API response")
    returned = {item["number"]: item for item in canonical["items"]}
    require(
        len(returned) == len(canonical["items"]) and returned.keys() == set(numbers),
        "Tasks API lookup did not account for the requested tasks",
    )
    root = f"/api/companies/{company}"
    safe_projects = {}
    found = {}
    for policy in policies:
        number = policy["number"]
        if not eligible_identity(policy, returned[number]):
            continue
        project_id = policy.get("project_id")
        if (
            policy.get("create_if_missing") is True
            and not policy.get("legacy_issue_id")
            and project_id is not None
            and project_id not in safe_projects
        ):
            project, _ = read(f"/api/projects/{project_id}")
            require(
                project.get("id") == project_id and project.get("companyId") == company,
                "Paperclip project outside approved identity",
            )
            safe_projects[project_id] = {"id": project_id, "companyId": company}
        for label in (f"empire-task={number}", f"empire-task-uuid={policy['id']}"):
            for row in issue_pages(read, root, label):
                issue_id = row.get("id")
                require(canonical_uuid(issue_id), "invalid Paperclip issue ID")
                require(
                    row.get("companyId") == company,
                    "Paperclip issue outside approved company",
                )
                found[issue_id] = row
                require(len(found) <= 2000, "Paperclip scope exceeds issue limit")
        if legacy := policy.get("legacy_issue_id"):
            row, _ = read(f"/api/issues/{legacy}")
            require(
                row.get("id") == legacy and row.get("companyId") == company,
                "legacy card outside approved identity",
            )
            found[legacy] = row
    observed = now()
    bundle = {
        "scope": scope,
        "canonical": {
            "workspace": scope["workspace"],
            "complete": True,
            "as_of": canonical["as_of"],
            "items": canonical["items"],
        },
        "paperclip": {
            "company_id": company,
            "complete": True,
            "as_of": iso(board_started),
            "projects": list(safe_projects.values()),
            "issues": list(found.values()),
        },
        "flow": flow,
    }
    return plan_projection(bundle, observed, priorities)


def apply_approved_backlog_task(
    number, scope, lookup, read, now, priorities, submit_single_writer, flow=()
):
    """Inspect current eligible cards before submitting a single approved create.

    A status PATCH cannot atomically check assignment and execution in the pinned
    Paperclip API. It must not use this path. The CLI never supplies a writer.
    """
    require(
        type(number) is int
        and any(task["number"] == number for task in scope["tasks"]),
        "task outside approved scope",
    )
    inspection = live_inspection(scope, lookup, read, now, priorities, flow)
    action = next((row for row in inspection["actions"] if row["task"] == number), None)
    if action is None:
        return None
    return _submit_backlog_create(action, scope["company_id"], submit_single_writer)


def _submit_backlog_create(action, company, submit_single_writer):
    require(
        action["method"] == "POST", "existing issue changes need an atomic write guard"
    )
    path = f"/api/companies/{company}/issues"
    require(action["path"] == path, "create outside approved company")
    body = action["body"]
    require(
        body["status"] == "backlog", "only an unassigned backlog create is eligible"
    )
    labels = body["kvLabels"]
    task_id = labels.get("empire-task-uuid")
    key = str(uuid5(NAMESPACE_URL, f"solo-empire-paperclip:{company}:{task_id}"))
    row = submit_single_writer(
        path,
        {
            **body,
            "idempotencyKey": key,
            "assigneeAgentId": None,
            "assigneeUserId": None,
        },
    )
    require(
        row.get("companyId") == company
        and canonical_uuid(row.get("id"))
        and row.get("status") == "backlog"
        and row.get("projectId") == body["projectId"]
        and row.get("kvLabels", {}).get("empire-task-uuid") == task_id
        and row.get("kvLabels", {}).get("empire-task") == labels["empire-task"]
        and assignment_clear(row),
        "Paperclip create response needs owner reconciliation",
    )
    return row["id"]


def read_json_file(path):
    with path.open("rb") as source:
        raw = source.read(MAX_RESPONSE + 1)
    require(len(raw) <= MAX_RESPONSE, "input file exceeded size limit")
    return json.loads(raw)


def inspect_from_file(path, priorities, flow_path=None):
    try:
        tasks_key = os.environ.get("EMPIRE_AUTOMATION_TOKEN_CLAUDE_TASK_READER")
        board_key = os.environ.get("PAPERCLIP_API_KEY")
        require(
            tasks_key and board_key,
            "approved Tasks reader and Paperclip board credentials are required",
        )
        scope = read_json_file(path)
        flow = read_json_file(flow_path) if flow_path is not None else []
        require(isinstance(flow, list) and len(flow) <= 100, "invalid task-flow export")

        def read(route):
            return request(
                http.client.HTTPConnection("localhost", 3100, timeout=15),
                board_key,
                route,
            )

        result = live_inspection(
            scope,
            lambda numbers: tasks_lookup(numbers, tasks_key),
            read,
            lambda: datetime.now(UTC),
            priorities,
            flow,
        )
    except ProjectionError as exc:
        raise SystemExit(f"live projection unavailable: {exc}") from None
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        raise SystemExit(
            "live projection unavailable: invalid scope or response"
        ) from None
    print(json.dumps(result, ensure_ascii=False, indent=2))
