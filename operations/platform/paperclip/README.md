# Paperclip pilot (fedora)

[Paperclip](https://github.com/paperclipai/paperclip) (MIT) shows and runs a team of AI agents: org chart,
tasks, budgets, approvals. Pilot since 2026-12-22, to see whether it can replace the dashboards we would
otherwise build. It owns no goals or tasks: those stay in the Tasks and Goals APIs.

Since #1140 it is a board to follow tasks, no more: status, kind of work, project, what waits for what, pull request, run,
last change, what blocks it. Who does the work, and how it goes, is in OpenBot. Nothing here assigns or wakes a bot.

On 2026-12-22 the open tasks were copied in as unassigned backlog with `import_tasks.py` (label
`empire-task=<number>`). The importer skips a number it finds and makes no updates. The copies do not
follow later changes.
Budgets count dollars only: an agent on a subscription never reaches one.

- Rootless podman user unit on fedora, apart from Docker, the CI runners and the registry.
- Open it at <https://mac-mini-macos.tailcb0ac1.ts.net> on every device with Tailscale on, the Mac too. One HTTPS name, so a
  password manager can remember the sign-in. `PAPERCLIP_PUBLIC_URL` is this address; a sign-in on `http://localhost:3100`
  does not hold any more (its cookies are for HTTPS), while API keys still work there.
- The way there: launchd job `com.bookchaowalit.paperclip-tunnel` on the Mac keeps an SSH tunnel to fedora up (the port
  is bound to fedora's loopback only), and the Mac serves it to the tailnet with
  `tailscale serve --bg --https=443 http://127.0.0.1:3100` (undo: `tailscale serve --https=443 off`). Never `funnel`.
- Sign-up is closed; the owner's account is the only one. On an empty volume, start once with
  `PAPERCLIP_AUTH_DISABLE_SIGN_UP=false`, make the owner's account, then set it back.
- Data (database, hourly dumps kept 7 days) is in the podman volume `paperclip-data`. There is no copy
  off this machine yet: keep nothing in it that matters.

## Rules

- Keep `paperclip.pod` (its `Network=`, `--dns` and `ExecStartPost=` lines), the `Pod=` line and `egress.nft`: they
  keep agents in the container away from our own machines. `Network=` leaves only the Wi-Fi way out; `egress.nft`
  refuses every private address (the LAN, the tailnet) in the pod's network namespace, where the container cannot
  change it. The rules load before Paperclip starts; if they do not load, it does not start.
- `codex-requirements.toml` is mounted read-only at `/etc/codex/requirements.toml`: Codex cannot use the apps
  connected to the ChatGPT account, such as Gmail (upstream advisory GHSA-gqqj-85qm-8qhf). Keep it; after an image
  update check `podman exec -u node paperclip codex features list` still shows `apps` false.
- The owner connected an OpenAI subscription on 2026-12-22. No `gh` login, home folder, Docker socket or empire
  token goes in until the owner says so.
- Never switch to `local_trusted` mode (GHSA-x8hx-rhr2-9rf7).
- The existing agent jobs (`agent-tasks`, `agent-automerge`) stay in charge; give Paperclip no task they can
  also pick up.

## Preview task reconciliation with fixtures

Run the existing importer entry point with `--plan-projection <fixture.json>`. It reads a local file and
prints candidate issue requests, totals and skipped task numbers without connecting to either service.
Run the checks with `python3 operations/platform/paperclip/task_projection_test.py` from the repository root.

- `scope` lists the expected `workspace`, Paperclip `company_id` and approved `tasks`. Each task supplies its
  canonical `number`, UUID as `id`, reviewed display `title`, and an optional exact `legacy_issue_id`
  for an existing copy without a canonical UUID label. A missing issue requires an approved `project_id`
  already present in the company's Paperclip project inventory and `create_if_missing: true`. The
  owner sets this flag only after checking the project for older copies, including cards with no
  identity labels. If an older copy exists, record its exact issue ID instead. A card without
  the `empire-task` label is refused even then: give it the label in Paperclip first.
- `canonical` supplies the scope's `workspace`, `complete: true`, and Tasks API batch-read fields
  `as_of` and `items`. `paperclip` supplies `company_id`, `as_of`, `complete: true`, company `projects` and full `issues`.
  Both inventories must be complete for the chosen scope. A later collector must finish pagination and
  read the issue's assignment, execution and claim fields before proposing changes to that card.
- `flow` is optional. Entries name `workspace` and `task` and supply the task-scoped `get_task_flow`
  result as `response`. Stale or missing evidence stays unknown. Freshness uses a two-minute fixture
  window. The Tasks API task status alone never supplies a session or run state.
- The planner uses canonical UUID, number, task version and observation time in issue labels. It skips
  ambiguous matches and assigned or running cards. It replaces the legacy description with approved
  display data when a card is adopted. Dependencies outside the approved scope appear as counts.
- The preview for the pinned release uses company-scoped issue creation and issue-scoped updates.
  It intentionally leaves assignment, execution policy and native blocker links out of the request.
  Native status updates can have side effects on existing Paperclip work. This preview has no apply mode.
  The fixture replay tests cover sequential recovery. Before a live writer can be enabled, use the
  existing approval path to verify active leases/wakeups, serialized writes and recovery after an
  uncertain POST. Live collection, scheduling and richer run/PR evidence depend on the approved
  upstream routes and are outside this fixture command.

## Inspect the approved board and Tasks API

On the Mac with the existing Paperclip tunnel, use
`python3 operations/platform/paperclip/import_tasks.py --inspect-projection <approved-scope.json>`.
The scope file is the `scope` object described above. A second file can supply the optional list of
task-scoped `get_task_flow` responses. Keep these inputs with the owner.

- The inspection reads the fixed Tasks reader gateway with
  `EMPIRE_AUTOMATION_TOKEN_CLAUDE_TASK_READER` and loopback Paperclip with `PAPERCLIP_API_KEY`.
  Supply only already approved credentials in the local process environment. The command prints
  neither a credential nor raw API bodies. Paperclip authorization uses its company-scoped board
  CLI login through the tunnel (`http://localhost:3100`). The signed-in owner approves the challenge in the browser.
  Do not request instance-admin access or paste the approval URL or credentials into chat.
- The collector looks up only approved task numbers, checks the returned UUIDs, and reads the
  corresponding issue labels and explicitly approved legacy issue IDs. It refuses incomplete
  pagination, incorrect company IDs and stale canonical snapshots. Complete label search results
  cover the requested labels only. Missing assignment or claim fields leave a card ineligible.
  Project lookups use the exact IDs approved for creation and check the returned company.
  Absent flow evidence stays unknown.
- Use `reconciliation` to compare each verified task number and canonical status with the matched
  Paperclip identifier and status. Check `skipped` for the reason when no card could be verified.
  Assigned cards can be compared when their identity is unambiguous. A repeated task or legacy
  issue UUID in the scope is rejected. A board read that takes over two minutes is rejected.
- The live CLI sends only GET requests. After the existing approval gate, an authorized single
  writer can call `apply_approved_backlog_task` for one task in the approved scope. It repeats
  inspection before every attempt, including retries. It creates only a missing, unassigned
  Backlog card in the verified company and project, and checks the returned identity. Paperclip's
  native create idempotency key is derived from company and task UUID and retained for seven days.
  The fresh identity lookup also catches a visible card after the key expires. The caller must
  stop for owner reconciliation if a previous create remains uncertain beyond that window.
  The helper rejects existing-card PATCH requests. The pinned API's atomic
  status precondition applies only to Backlog-to-Todo promotion and cannot also guard assignment.
  Do not enable card writes while the applicable single-writer and authorization checks are open.
- The observation time on a card records the last projected change. Re-reading an unchanged task
  does not produce a write solely to advance that timestamp.

## Keep the cards in step with the Tasks API

`task_sync.py` goes one way, Tasks API to Paperclip. It finds a card by its `empire-task` label and changes only its
status and its `empire-*` labels; title and text stay. It never assigns an agent, and it leaves alone a card that
somebody holds, that has a parent, or that other cards wait for. Without `--apply` it only shows what it would do.

A card with steps of review or approval (`executionPolicy` or `executionState`) gets no write at all, not even a label:
Paperclip itself then names the agent of the next step and starts it (its `issue-execution-policy.ts`). The run counts such
a card as `review_in_paperclip` when its status or its `empire-waits-for` is due. Paperclip's list always leaves these two
fields empty, so each card is read by itself before its change, also for a look.

Paperclip refuses (422) two plain status changes, tried on the pinned image on 2026-12-24: `in_progress` without a
holder, and `blocked` without a word on who unblocks it. So the owner of the key holds the cards in progress (label
`empire-held=sync`, given back when the work stops), and blocked cards name the board. The requests that
`--plan-projection` shows do not have these fields yet, so Paperclip would refuse them for those two states.

Each card also shows, as Paperclip work products (`task_links.py`, one of each per card, changed in place):

- the task's pull request: its state, checks, review and newest commit on GitHub;
- the Claude session of its newest agent run, on WSL or the Mac;
- whether that AI is still at work, with the time of its last sign (Bangkok time). "Quiet" is no sign for 20 minutes. The
  card is as old as the last sync (10 minutes, 20 at night), so go by the time in it;
- the OpenBot chat to ask about it, on open tasks tagged `agent:claude` and on tasks with a run. OpenBot can link to the
  chat with one bot only, not to a room or a task, so it is the same link on every card, and its title says that it does not
  open the task: `PAPERCLIP_SYNC_OPENBOT_URL` in
  `~/.config/paperclip-task-sync.conf`, in quotes (in OpenBot: the chat's menu, Copy link).

The label `empire-waits-for` names the unfinished tasks this one waits for (`#12 #13`). They are not Paperclip's own
blockers, which can wake agents: when the last blocker of a card is done, Paperclip starts the agent that holds the card
(`issue_blockers_resolved` in its `issue-dependency-wakeups.ts`), and an assignee is started when it is named. For the same
reason the sync never names an agent; the only holder it sets is the owner, on cards in progress.

The label `empire-type` is the kind of work, to filter the board by (`kvLabel=empire-type=research` in the API): the tag
`work:<kind>` of the task, else `code` when it has a `repo:` tag, else `none`. The title is never used to guess. After the
first install the labels come over a few runs, open tasks first (`type_later` in the output counts the rest). They are
written last and by themselves, never with a status or the link to a task, so a new card has its kind from the next run on.
A card that refuses the label is counted in `type_left` and the others go on. Any other failure there or in the facts does
not stop the rest; the run then ends with that message.

The card's document "ความคืบหน้าของ AI (สด)" (key `empire-progress`) has two parts, each under its own heading. The first,
"ข้อมูลงาน (อ่านอย่างเดียว)" (`task_facts.py`), says in words: the task's number
in the Tasks API, status and kind; what it waits for and what waits for it, by number and status; why it is stuck; the pull
request; the newest run; the OpenBot chat; when the task last changed and when this was written. The steps of a running AI
(next chapter) are the second part; each writer keeps the other's. The document keeps the title it had before the facts
came, because an older `task_live.py` writes to that title only: after a rollback the live steps go on.
For a rollback put all files of this folder back together, never `task_sync.py` alone: they use each other.

- "None" and "could not be read" are different words. What waits for a task is known for tasks that have a card here only.
- Another task stands there by its number, never its title. Its status is there too when its card is open to all: not private
  or hidden, nor in a project that is not open. Which cards are open is read again right before the facts are written.
- When the run records cannot be read, nobody knows which repository a task is about: the documents stay as they are.
- Why it is stuck, in fixed words: that the owner put it on hold with `สั่ง: ติด <reason>` and when, or that it waits for
  tasks or for the owner's decision. The reason itself is not copied, nor anything else from the notes: its comment may be
  deleted by now. The card says to look in the notes.
- It is written only when something changed, at most 60 cards in a run. A new card has it from the next run on, a task that
  was finished before gets none, and a card held in Paperclip is left alone.

Runs on the Mac reach WSL with the Mac's report of every minute (hub `run_records.py`, `send_runs`). When the Mac sleeps, a
run that had not ended there shows as not known. A Claude session somebody opened by hand is no agent run and is not shown.

Known limit: Paperclip cannot check a card and change it in one step. The sync reads each card again right before its
change and checks the answer; when an agent got the card in between, the run stops and names it.

```bash
# on WSL, from this folder
./task_sync.sh --login    # prints a page to approve while signed in to Paperclip; the key lasts 30 days
./task_sync.sh            # look
./task_sync.sh --apply    # change; a second run right after must change nothing
```

Every 10 minutes (20 at night) by itself, once the owner agreed to card writes (see the single-writer check above):

```bash
mkdir -p ~/.local/share/paperclip-task-sync
cp import_tasks.py task_projection.py task_projection_live.py task_links.py task_facts.py task_sync.py task_sync.sh ~/.local/share/paperclip-task-sync/
cp paperclip-task-sync.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now paperclip-task-sync.timer
```

New tasks get a card only when `PAPERCLIP_SYNC_EXCLUDE` (in `~/.config/paperclip-task-sync.conf`) holds the pattern of
words that must stay out, in quotes: `PAPERCLIP_SYNC_EXCLUDE="word|other"`. Off: `systemctl --user disable --now paperclip-task-sync.timer`.

## The steps of a running task, live

`task_live.py` shows on the card what the AI is doing now, about ten seconds after it happens: the part "ความคืบหน้าของ AI
(สด)" of the card's document has a line for each step (done, going, not begun), each round with its time, how the check went, what stopped the run,
what comes next, and how earlier runs ended. The title of the "agent" work product has the step and the last sign.

- It reads the hub's run records (`run_records.py progress`), never the tasks database. What a task waits on is in the label
  `empire-waits-for`, from the sync.
- The document is changed in place, only when a step changed (Paperclip keeps each as a revision); the last sign at most once a
  minute. No comment is written, so nobody is notified and no agent wakes.
- Only the cards that the last `task_sync.py --apply` found safe (`live-cards.json`, at most two hours old), read again right
  before each write: the task's own, not private, held by nobody else. A run whose repository, branch or pull request has a
  word of `PAPERCLIP_SYNC_EXCLUDE` is not shown, and nothing is without that pattern. The key and the tunnel are there only
  while a run goes.
- The title of the "agent" work product has one writer at a time: for a quarter of an hour after a live write the sync leaves
  it alone.
- A locked document, a card that changed meanwhile, or one that Paperclip refuses (400, 404, 409, 413, 422, 423) is left for
  ten minutes; the others go on.
- When `~/.config/paperclip-task-sync.conf` changes, the writing stops and goes on with the new settings; with other words in
  `PAPERCLIP_SYNC_EXCLUDE` only after the next `task_sync.py --apply` made its list with them.
- Only fixed words, numbers and times: never a prompt, an answer or what a check said.

It needs the hub from bookchaowalit/bookchaowalit-empire#289 on: its `run_records.py progress` says in which repository and on
which branch each run works, and says so of a newest run that has no steps (a resumed session). With an older one it
waits and writes nothing.

```bash
bash task_sync.sh --live-look   # what would be written now, with the settings of the file; sends nothing
cp import_tasks.py task_projection.py task_projection_live.py task_commands.py task_live.py task_links.py task_facts.py task_sync.py task_sync.sh \
  ~/.local/share/paperclip-task-sync/   # all together: they use each other
cp paperclip-task-live.service paperclip-task-sync.service paperclip-task-commands.service ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now paperclip-task-live.service
```

Off: `systemctl --user disable --now paperclip-task-live.service`. The document stays on the cards as it was.

## Commands from the cards

Write a comment on a card whose first line starts with `สั่ง:` (or `cmd:`). It is carried out on the task in the Tasks
API within about a minute (10 at night, 00:00-07:00), the answer comes under it, and the card follows. `สั่ง: ช่วย` lists
them:

| Comment | What it does |
|---|---|
| `สั่ง: เสร็จ` / `พร้อมทำ` / `กำลังทำ` / `ยกเลิก` | the task's status |
| `สั่ง: ติด <reason>` | blocked, with the reason in the notes |
| `สั่ง: ด่วน`, `สั่ง: ความสำคัญ สูง` | priority, on the card too |
| `สั่ง: กำหนด 2027-01-15` | due date (`ไม่มี` takes it away) |
| `สั่ง: โน้ต <text>` | a line in the task's notes |
| `สั่ง: ให้ AI ทำ owner/repo` | puts the task in the agent queue (`agent:claude`, `repo:`); the queue's own rules still hold |
| `สั่ง: สร้างงาน` | on a card made by hand: makes a task from it and ties the card to it |

A card made by hand is only a note until you write the comment `สั่ง: สร้างงาน` under it. The card itself does not say so: a
comment from the sync could wake an agent that took the card a moment before, and Paperclip has no way to write one that
surely wakes nobody. The label `empire-order` shows how far an order is:

| `empire-order` | Meaning, and what to do |
|---|---|
| `hint` | no order yet (only on cards from before 29 December 2026, when a comment said how) |
| `pending` | the order is seen and being carried out; after a failure it is tried again by itself |
| no such label, but `empire-task` | the task is made: its number is there and in the answer. A second order makes no second task |
| `error` | not made; the answer under the order has the reason. Put it right and write the order again |
| `error-agent-holds-card` | a Paperclip agent holds the card. There is no answer, because a comment would wake the agent. Take the agent off the card, then write the order again |

- **Only the owner's own comments count**: written by the user of the key, with no agent and no agent run behind them.
  Moving a card is no command and is moved back by the sync, which works with the owner's key, so that Paperclip cannot
  tell the two apart.
- The Tasks API stays the only truth. Each change goes with the version that was read (`If-Match`), and a newer change is
  never overwritten; closing a task has no such check in the API, so the note before it carries it.
- A card with steps of review or approval in Paperclip is not changed, because that can start the reviewer: no task is made
  from it, `empire-order` does not show there, and a new priority is on the task only.
- A command is done once: the task's notes keep the comment's id. One older than 24 hours is not carried out.
- Refused: tasks that are private, archived or an approval gate (`agent:gate`), and an AI job or a new task with the words
  of `PAPERCLIP_SYNC_EXCLUDE`. A card that a Paperclip agent works on is left alone, without an answer.
- A running AI job is not stopped by `ยกเลิก`; it is only not merged any more.
- Record: `~/.local/state/paperclip-task-sync/commands.jsonl` on WSL (no comment text). The key that may change tasks is
  fetched only when a command waits, and never gets near the container.

```bash
./task_sync.sh --commands --look   # what is waiting; changes no task and no card
cp task_projection.py task_commands.py ~/.local/share/paperclip-task-sync/   # with the files above
cp paperclip-task-commands.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now paperclip-task-commands.timer
```

Off: `systemctl --user disable --now paperclip-task-commands.timer`.

## A card made by hand can start a Paperclip agent

It happened: a new card was taken by an agent at once, and tried five times. The cause is in Paperclip itself (read in the
source of the pinned release, `ui/src/components/NewIssueDialog.tsx`), not in the sync or in a setting of ours: the window
for a new task fills in an assignee when none was picked. It takes the one last used in that browser, else the company's
primary agent, else the one with the role `ceo`, else the first in the list. A card with an assignee starts as `todo`, and
that wakes the agent. There is no setting for it in that release that we found.

The sync does not take agents off such cards. Paperclip stores the filled-in agent just like one the owner picked, so the
sync would undo the owner's own choice, and the agent has started before the next run anyway.

What the owner can do, in this order (nothing of it was done here):

1. In Paperclip, open each agent and choose Pause. A paused agent is not started, whatever card names it. Undo: Resume; what
   was written to it meanwhile may start it then. This is the one step that surely stops it.
2. In the window for a new task pick yourself as assignee, once in each browser: it is then the one last used, and fills
   itself in the next time. Orders work on a card that you hold.

## Install or update

```bash
secret ensure /homelab PAPERCLIP_BETTER_AUTH_SECRET
secret ensure /homelab PAPERCLIP_TOOL_SIGNING_SECRET
secret run --from /homelab:PAPERCLIP_BETTER_AUTH_SECRET,PAPERCLIP_TOOL_SIGNING_SECRET -- bash push-keys.sh
ssh fedora-ts mkdir -p .config/paperclip .config/containers/systemd
scp codex-requirements.toml egress.nft fedora-ts:.config/paperclip/
scp paperclip.pod paperclip.container fedora-ts:.config/containers/systemd/
ssh fedora-ts 'systemctl --user daemon-reload && systemctl --user stop paperclip && systemctl --user restart paperclip-pod && systemctl --user start paperclip'
```

Never `restart paperclip` alone: it is the pod's only container, so stopping it stops the pod and the start then fails.
Use the stop, restart, start order above.

On the Mac, copy the plist to `~/Library/LaunchAgents/` and run
`launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.bookchaowalit.paperclip-tunnel.plist`.

To update: read the release notes and advisories, take the digest of the image tagged `sha-<release commit>`, check
it with `gh attestation verify oci://ghcr.io/paperclipai/paperclip@<digest> --owner paperclipai`, change `Image=`.

After any change, check from inside the container that our machines (fedora's tailnet and LAN addresses, another
machine on the LAN, the router) are out of reach and the internet is not: four `blocked`, then one `reach`.

```bash
ssh fedora-ts 'podman exec -u node paperclip bash -c "for t in 100.71.56.105/22 192.168.152.12/22 192.168.152.10/22 192.168.152.1/80 github.com/443; do timeout 5 bash -c \"</dev/tcp/\$t\" 2>/dev/null && echo reach \$t || echo blocked \$t; done"'
```

## Remove

On fedora: `systemctl --user stop paperclip paperclip-pod`, delete the two unit files and `~/.config/paperclip/`, then
`systemctl --user daemon-reload`, `podman volume rm paperclip-data` and
`podman secret rm paperclip-better-auth-secret paperclip-tool-signing-secret`.

On the Mac, so that the tunnel does not come back at login and nothing else on port 3100 is served to the tailnet:

```bash
launchctl bootout gui/$(id -u)/com.bookchaowalit.paperclip-tunnel
rm ~/Library/LaunchAgents/com.bookchaowalit.paperclip-tunnel.plist
tailscale serve --https=443 off
tailscale serve status   # shows no proxy to 127.0.0.1:3100
```
