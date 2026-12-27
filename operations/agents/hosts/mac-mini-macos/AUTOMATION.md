# Hooks, guards and scheduled AI jobs around the Mac's sessions

Part of the Mac's operator manual (`OPERATOR.md`), kept apart so that only work on the hooks, or a stop that is not
clear, reads it. Installed to `~/.config/agents/AUTOMATION.md`.

## Session alerts, start brief and deploy check

Claude Code here also runs hook `~/.claude/hooks/session_hooks.py` (hub `infra/scripts/agent/`):

- When a session waits for the owner (a question, a permission prompt, idle), it queues an
  `agent_session` alert in our notifications system; its dispatcher sends it to Telegram on the
  next run (every 30 min, not 22:00-07:00). One per session and kind per hour; when the owner
  answers in the session first, the alert is closed and never sent.
- At session start the agent gets a short brief: the system the folder deploys (hub registry),
  the top goals and blocked areas (knowledge snapshot).
- After a deploy (`railway up/redeploy`, `vercel --prod`, `wrangler deploy`, `gh pr merge`) the
  agent is told the health URL to check. Before it stops, the hook calls that URL itself and
  blocks once if it does not answer 200: roll back if the deploy broke it; if it was already down
  before, a rollback will not help, so tell the owner.

- After every turn the session writes its diary entry to the knowledge store
  (`diary/entries/<date>/agent-sessions/<name>.md`): status, the `ตัดสินใจ:` lines, PRs and the
  plan, and the model use with its cost at API prices (an estimate); text that looks like a key is
  hidden. Before a long chat is compacted, the owner's last messages, the plan, decisions and PRs
  are saved and given back to the agent after it.
- `gh pr create` is stopped once until a test, lint, type check or build ran on the repo's files
  as they are now (edits by any tool count). The same command again goes through (docs only).
- A WSL timer (`agent-weekly.timer`, daily 07:30) writes last week's report once,
  `diary/weekly/<year>-w<week>-agent-sessions.md`: sessions per goal, top goals nobody touched,
  decisions, PRs and the costliest sessions, plus one alert. Look ahead:
  `python3 infra/scripts/agent/agent_weekly.py --dry-run` on WSL.

- When a day's model use reaches `AGENT_DAILY_BUDGET` dollars (default 100, API prices) one alert
  is sent with the costliest sessions.
- A WSL timer (`agent-followup.timer`, daily 09:00) sends one alert for pull requests that agent
  sessions opened and left open for more than a day (failing checks named), each at most once a week.
- Auto-repair (`job_autorepair.py`; WSL timer `job-autorepair.timer` every 30 min for wsl, fedora,
  beelink and asus-pve, launchd `com.bookchaowalit.job-autorepair` for this Mac): each failed scheduled
  job (systemd unit or `com.bookchaowalit.*` launchd job) goes once a day to a headless `claude -p` run
  with its logs; repo fixes go through a PR, host fixes only if they can be undone. What it cannot fix
  reaches the owner in one alert. Outcomes: `~/.local/state/session-hooks/autorepair-log.jsonl`; look
  first with `--dry-run`. Off: `AUTOREPAIR=off`; leave a unit alone: `AUTOREPAIR_SKIP=<unit>,...`.
- When a session ends with files not committed or commits not pushed in one of the owner's
  repositories that it worked in (on this Mac, or on WSL over `ssh wsl`), one alert names them.
- When one session's model use passes `AGENT_SESSION_BUDGET` dollars (default 30, API prices), one
  alert names it.
- Every hook writes what it did to one log (hub `hook_log.py`; here `~/.claude/state/hook-log/`, sent
  to WSL `~/.local/state/session-hooks/hook-events.jsonl` after each session): each stop, question
  and warning, each command sent again to get past a stop-once, and each time a hook itself breaks.
  The weekly report has a Hooks table per check and names checks that are sent again most of the
  time (noise, or too strict). The first time in a day that a hook breaks, one alert names the hook
  and the place in the code. A broken hook lets the work through, so look at it. Off: `HOOK_LOG=off`.
- A self-test checks every day that the guards still work: it runs each registered hook (Claude
  and Codex, here and on WSL) on made-up commands (print a key, delete a code folder, a paid step,
  sending in the owner's name, a company repo, a question, a reply asking for a key) and checks the
  answer. It also fails when hooks are turned off, the Codex hooks are missing, or a Codex hook is new
  or changed and not yet approved in Codex `/hooks`. It runs from session start, a launchd job here
  (`com.bookchaowalit.hook-selftest`, every 6 h, log `~/Library/Logs/hook-selftest.log`; install with
  `hook_selftest.py --install-schedule`) and the WSL `agent-weekly.timer`, at most once in 20 hours.
  It also checks that every Claude guard is registered and linked to the hub, and that the merge and
  deploy checks are not switched off. A Claude guard that went missing is put back by itself
  (`install_claude_hooks.py`: only adds, keeps a backup; run it by hand on a new machine).
  A failure sends one alert a day. Run it by hand: `python3 infra/scripts/agent/hook_selftest.py`.
  Off: `HOOK_SELFTEST=off`.
- Done check: when a session edited code in a repo (with an edit tool or a shell command) and no
  test, lint, type check or build ran on the files as they are now, the session is stopped once before
  it ends and told to check its work. Off: `DONE_CHECK=off`.
- Merge check: `gh pr merge` goes through only when every check on the pull request's latest commit
  passed, and only pinned to that commit (`--match-head-commit <sha>`; the stop names it) and without
  `--auto`. Failing, running or unreadable checks stop it every time; Actions workflows that have not
  started are waited for (a repo whose workflows never run on pull requests passes after a few
  minutes). Also inside ssh and `bash -lc`. Off: `MERGE_GATE=off`.
- Deploy check: a production deploy (`railway up/deploy/redeploy`, `vercel --prod`, `wrangler deploy`)
  from a repo whose files as they are now had no test, lint, type check or build in this session is
  stopped once; the same command again goes through. A deploy over ssh is not checked here.
  Off: `DEPLOY_GATE=off`. The health check after a deploy finds the same systems (also inside
  `bash -lc` and with `--cwd`) and names how to roll each one back.
- WSL runs the AI jobs below (owner decision 2026-12-24); they go on while this Mac is off, and the Mac never
  takes one over. Here you open Claude or OpenBot to follow them: a task or fix job runs as a session in
  Claude (Remote Control, name `WSL · ...`; switch file `~/.config/agent-remote-sessions/on` on WSL); reviews have none,
  and a session that cannot start falls back to `claude -p`, seen in the log only. Changes of the
  owner's `agent:claude` tasks go to the OpenBot channel `Empire Tasks` (WSL `openbot-mirror.timer`, every
  10 minutes, read only; roadmap tasks are not shown there). This Mac sends WSL the branches worked on here
  every minute (`com.bookchaowalit.agent-writers`, log `~/Library/Logs/agent-writers.log`; install with
  `agent_automerge.py --install-writers`), so WSL leaves those alone (work begun since
  the last report is not seen yet).
- Pull requests an agent left open are merged by a WSL timer (`agent_automerge.py`,
  `agent-automerge.timer`, hourly; log `ssh wsl journalctl --user -u agent-automerge`; install there with
  `agent_automerge.py --install-schedule`): only personal repos, as soon as it is ready (no
  waiting time unless `AUTOMERGE_IDLE_HOURS` is set above 0; a draft, a `hold` label, or unfinished work in a
  checkout of its branch used in the last 30 minutes, here or on WSL, makes it wait; the exact rules are in the
  script's docstring), every check passed, no change
  request, and a Codex review of the diff with no findings; it looks again just before merging. A change to
  UI files also needs an AI look at its design-floor screenshots (every page at phone and desktop width,
  before and after; a headless Claude Code that may only read): it merges only on `UI OK`, and the
  alert says the AI looked so you can look afterwards. A repo with no website gets an AI read of the code instead: it needs the
  GitHub topic `library`, no design-floor check, no entry in the hub registry and no deployment, and must be
  a JavaScript package with no page, server, Storybook or nested package, both before and after the PR.
  A website with no design-floor check at all is built on WSL instead (one a run; npm projects with a
  `package-lock.json`): the base and the PR are each installed (`npm ci --ignore-scripts`, which may download),
  then built and served in a bubblewrap sandbox (keeps writes to its own folder, cannot read keys or the home folder,
  no network out). Chrome takes the whole page at 390 and 1440 px of
  the home page, the pages the PR adds, changes or removes as Next.js `app/`/`pages/` routes, and links of the
  home page, up to 8 in all; it is in the sandbox's network only. The same AI looks
  at before and after. A build that fails there, a PR that changes more than 6 such pages, or one that changes a page
  that cannot be pictured (an address with `[id]`, a loading or error screen) is held. Known limits: a page of
  another framework is seen only if the home page links to it.
  A branch behind its base is brought up to date; failed CI runs of the pull request are run once more; a
  Vercel build stopped by the account's build limit is built again later (an empty commit); a check that
  fails on the base branch too is named as broken setup. A pull request whose own checks still fail, or
  whose Codex review found something, or that has a merge conflict, gets a fix job (headless Claude Code,
  at most 2 per PR, 3 a run and 20 a day: `AUTOFIX_PER_RUN`, `AUTOFIX_PER_DAY`). For a conflict it merges
  the base in. For a change that the title and description do not cover, it undoes that part, or describes a small, harmless one at the
  top of the description, which the next review judges and the alert names. Otherwise it commits a fix in a fresh clone and the job pushes it to that PR's branch only (never main, a
  protected branch, `.github/` or `.env` files), then the next run checks and reviews it again. It never
  merges around a failing check: what the fix job cannot fix and the rest come to you in one
  alert (each once a week). A label
  `hold`, `wip` or `do-not-merge`, or WIP / DO NOT MERGE in the title, keeps one open.
  Look first: `agent_automerge.py --dry-run`. Off: `AUTOMERGE=off`. A check that fails on main too gets an agent pull request that fixes it on main (once a week per check),
  and once a day a duplicate Vercel project (same repo, its last 2 production deploys failed, no domain of its
  own, while the real one works) has its Git link removed: reversible, the project is never deleted.
- Planned roadmap tasks start by themselves: a WSL timer (`agent_tasks.py`, `agent-tasks.timer`,
  every 2 h; log `ssh wsl journalctl --user -u agent-tasks`; the Mac's launchd job of that name stays loaded but
  picks nothing, only for a task sent here by name; install there with `agent_tasks.py --install-schedule`) takes one
  planned task of `repository-catalog/roadmaps/*.yaml` a run (no daily limit unless
  `AGENT_TASKS_PER_DAY` is above 0), has a headless Claude Code do it
  on `agents/task-<id>` and opens an agent pull request that the job above merges once it passes. It leaves
  company repos, tasks that decide for you (classify, archive, pricing, publish, deploy, domains, keys, legal,
  outreach) and repos where 3 agent pull requests are stuck (a conflict, a failed check, changes asked for in a
  review, or reported as held by the merge job and not changed since; ready ones do not count). The owner's own
  tasks (`agent:claude`) come first and are not held back by other tasks' open pull requests. Look first: `agent_tasks.py --dry-run`. Off:
  `AGENT_TASKS=off`.
- Checks that only shape how work is done (long job, PR check, done check) soften themselves: when
  60% or more of at least 5 stops in 14 days were sent again anyway, that check is off for 28 days and
  one alert names it. The money, sending, key, company, delete and commit checks never soften.
  Off: `HOOK_TUNING=off`.

Fails open. Off: `SESSION_HOOKS=off`, `PR_TEST_GATE=off`, `BUDGET_ALERT=off`, `LEFTOVER_ALERT=off`.

Hook `~/.claude/hooks/agent_guards.py` keeps these owner rules:

- A step that costs money (`prod ai i2v|lipsync|lora|talk|sfx`, `CLOUD=1`, buying a domain,
  Stripe writes, new paid hosting) shows the owner a permission prompt first.
- NexaTech (company) work and data are blocked: cloning or copying its repositories, hosts or
  files (booknexatech, hamuesoh, nexatech-empire, CuteERP and similar names), writing into a
  company folder, and the Microsoft 365 and Leantime connectors.
- Posting or sending in the owner's name (`prod post --yes`, a messaging, email or social API
  call that sends, a connector that sends, replies, forwards, shares or publishes, an invite with
  guests) shows the owner a permission prompt first.
- A long job over ssh (upgrade, restic, vzdump, rsync, build ...) that is not detached is stopped
  once with the `systemd-run` command to use; the same command again runs.

Off: `AGENT_GUARDS=off` (all), `SPEND_GUARD=off`, `NEXATECH_GUARD=off`, `SEND_GUARD=off`,
`LONGJOB_GUARD=off`, `MAIN_GUARD=off`, `KEY_GUARD=off`, `HOST_MANUAL_GUARD=off`, `MIGRATION_GUARD=off`,
`PACKAGE_GUARD=off`, `BIGFILE_GUARD=off`, `OUTPUT_KEY_GUARD=off`, `KEY_ROTATE_ALERT=off`, `EDIT_CHECK=off`,
`LOOP_GUARD=off`, `INJECTION_GUARD=off`.

The same hook also stops once (the same command again goes through):

- a `git commit` on main/master (make a work branch first);
- a commit whose changes look like they hold a key or password (it names file:line, never the
  value), and a command that writes files and commits them in one go; commits on WSL are checked
  there over ssh;
- the first ssh to beelink, asus-pve or fedora (or a guest) in a session, until its AGENTS.md is read;
- a commit that adds files over 5 MB, `node_modules`, `.venv`, build caches or env files.

It asks the owner before production database migrations whose new files drop or rewrite data, and
before installing or running (or adding to package.json, a requirements file or pyproject.toml) a package from npm or PyPI whose name is one letter from a popular
one, that does not exist, that is under 30 days old, or (npm) that has under 500 downloads a week.
After each step (`--post`, a PostToolUse hook):

- an edited file is checked at once (Python, JSON, TOML, shell and JavaScript syntax; ruff on Python
  when it is installed) and the agent is told what to fix;
- a key in what a tool returned: the agent is told once not to repeat it, and the owner gets one alert
  per key to rotate it (the kind of key and the folder, never the value);
- the same command with the same result a third time: the agent is told to change course; a sixth
  time, the owner is alerted;
- text from the web, mail or other connectors that tries to instruct the agent is flagged to it as
  data, not the owner's word.

Hook `~/.claude/hooks/infra_destructive_guard.py` asks before a step that deletes for good
(`rm -rf` of a whole home or code folder, `DROP`/`TRUNCATE`/`DELETE` without `WHERE`, docker
volumes, `terraform destroy`, `kubectl delete`, `git clean`, `git stash clear`, Proxmox destroys
and the like). For a Proxmox guest or a database it also says how old the newest backup on beelink
is (`BACKUP_NOTE=off`).
