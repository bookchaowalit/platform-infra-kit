"""prod-ai bench: the same small made-up work run through tools and factories,
scored, and compared with the last run, so a change that makes the work worse
or slower shows before it reaches a client.

  prod-ai bench [ONLY=a,b] [AI=1] [KEEP=1]        (from the Mac: prod bench)
  prod-ai bench history [CASE]                     the runs so far

The inputs are prod selftest's made-up files (two test videos with a tone, one
with subtitles, a logo, a photo, a click track) and two pictures for a series.
Each case runs as a job would (prod-ai, the installed tools) and is scored by
prod score: measured only (sharpness, exposure, loudness, qc), or with the AI
parts too with AI=1 (it takes the GPU, a few minutes more). Its runs are test
runs: prod score report leaves them out.

A case is marked
  FAIL     it stopped with an error, or made no file
  worse    its score is 5 or more below the last run's
  slower   it took over 1.5 times as long as the last run (and 5 s more)
and the run ends with exit 1 when any case failed or got worse.

History: one line per case and run in ~/art/scores/bench.jsonl (the time, the
score, the seconds, and a short fingerprint of the installed tools, so a
change in the numbers can be put next to a change in the code).

Settings:
  ONLY=layout,factory-graphic   only these cases (names as in the table)
  AI=1                          score with the AI parts (GPU)
  KEEP=1                        keep the folder with the inputs and results
"""

import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

PROD_AI = pathlib.Path.home() / ".local/bin/prod-ai"
INSTALLED = pathlib.Path.home() / ".local/share/prod"
STORE = (
    pathlib.Path(os.environ.get("PROD_ROOT", str(pathlib.Path.home() / "art")))
    / "scores"
)
TIMEOUT = 900  # seconds a case may take
WORSE = 5  # score points below the last run
SLOWER = 1.5  # times as long as the last run (and SLOWER_S seconds more)
SLOWER_S = 5

# name, the prod-ai tool, input folder, settings. Nothing here loads a model on the GPU
# (the bench does not wait for the GPU queue): captions reads its .srt, the demo
# factory leaves out captions and posttext.
CASES = [
    ("layout", "layout", "img", {"TITLE": "ทดสอบ|สองบรรทัด", "PRICE": "99.-", "CTA": "สั่งซื้อ"}),
    ("grade", "grade", "vid", {"LUT": "film"}),
    ("screen", "screen", "vid", {}),
    ("captions", "captions", "cap", {}),
    ("beatcut", "beatcut", "beat", {"TRACK": "song.wav", "LENGTH": "6"}),
    ("uipop", "uipop", "vid", {"TEXT": "ทดสอบ"}),
    ("mockup", "mockup", "img", {"ON": "mug"}),
    ("factory-graphic", "factory", "set",
     {"FACTORY": "graphic", "TITLE": "ทดสอบ", "PRICE": "99.-", "SKIP": "posttext"}),
    ("factory-demo", "factory", "vid", {"FACTORY": "demo", "SKIP": "posttext,captions"}),
]  # fmt: skip


def fingerprint(folder=INSTALLED):
    """A short hash of the installed tools: the same code gives the same one."""
    h = hashlib.sha256()
    for f in sorted(pathlib.Path(folder).glob("prod_*.py")):
        h.update(f.name.encode())
        h.update(f.read_bytes())
    return h.hexdigest()[:10]


def make_inputs(base):
    from prod_selftest import ff, make_inputs as selftest_inputs  # noqa: PLC0415

    selftest_inputs(base)
    (base / "set").mkdir()
    for name, src in (("one", "testsrc=s=1200x1500"), ("two", "smptebars=s=1200x1500")):
        ff(
            "-f",
            "lavfi",
            "-i",
            src,
            "-frames:v",
            "1",
            str(base / "set" / f"{name}.jpg"),
        )


def history(store=None):
    path = pathlib.Path(store or STORE) / "bench.jsonl"
    rows = []
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue
    return rows


def last_of(rows, case):
    return next(
        (r for r in reversed(rows) if r.get("case") == case and r.get("ok")), None
    )


def judge(row, prev):
    """FAIL, worse, slower, or '' against the last good run of the case."""
    if not row["ok"]:
        return "FAIL"
    if prev is None:
        return ""
    marks = []
    if (
        row.get("score") is not None
        and prev.get("score") is not None
        and row["score"] <= prev["score"] - WORSE
    ):
        marks.append("worse")
    if (
        prev.get("seconds")
        and row["seconds"] > prev["seconds"] * SLOWER
        and row["seconds"] > prev["seconds"] + SLOWER_S
    ):
        marks.append("slower")
    return ", ".join(marks)  # fmt: skip


def ai_of(asked, scored):
    """How a run was scored: True (with AI), False (measured only), or partial
    (AI asked, but prod score could not do all of it: the GPU was busy)."""
    if not asked:
        return False
    return True if scored else "partial"


def write_job_env(out, tool, env):
    """What prod score reads to know the tool and that this is a test run."""
    lines = [f"setting=TOOL={tool}", "setting=TEST=1"]
    lines += [f"setting={k}={v}" for k, v in env.items() if k != "TOOL"]
    (out / "_job.env").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_case(base, name, tool, folder, env, use_ai):
    out = base / f"out_{name}"
    out.mkdir()
    t0 = time.time()
    try:
        p = subprocess.run([str(PROD_AI), tool, str(base / folder), str(out)], env={**os.environ, **env},
                           check=False, capture_output=True, text=True, timeout=TIMEOUT)  # fmt: skip
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "seconds": round(time.time() - t0, 1),
            "note": f"no result after {TIMEOUT}s",
        }
    took = round(time.time() - t0, 1)
    (base / f"{name}.log").write_text(p.stdout + p.stderr)
    made = [f for f in out.iterdir() if f.is_file() and not f.name.startswith("_")]
    if p.returncode or not made:
        why = (p.stderr or p.stdout).strip().splitlines()[-1:] or [""]
        return {"ok": False, "seconds": took, "note": f"exit {p.returncode}: {why[0][:120]}" if p.returncode
                else "made no file"}  # fmt: skip
    write_job_env(out, tool, env)
    cmd = [str(PROD_AI), "score", str(out), "--fresh"] + ([] if use_ai else ["--no-ai"])
    s = subprocess.run(
        cmd, check=False, capture_output=True, text=True, timeout=TIMEOUT
    )
    (base / f"{name}.score.log").write_text(s.stdout + s.stderr)
    try:
        scored = json.loads((out / "_score.json").read_text())
        score = scored["score"]
    except (OSError, ValueError, KeyError):
        score = None
    if (
        score is None
    ):  # a run with no score cannot show a drop, and must not be the next one's base
        return {
            "ok": False,
            "seconds": took,
            "note": f"no score (prod score exit {s.returncode})",
        }
    # what was really scored: the GPU may have been busy, and the AI parts left out
    return {"ok": True, "seconds": took, "score": score, "ai": ai_of(use_ai, scored.get("ai")),
            "note": f"{len(made)} file(s)" + ("" if scored.get("ai") or not use_ai else ", no AI (GPU busy)")}  # fmt: skip


def show_history(case=None):
    rows = [r for r in history() if not case or r.get("case") == case]
    if not rows:
        print("no bench runs yet: prod bench")
        return
    for r in rows[-60:]:
        score = "-" if r.get("score") is None else r["score"]
        print(f"{r['time'][:16]}  {r['case']:16} {'ok  ' if r['ok'] else 'FAIL'} "
              f"{r['seconds']:6.1f}s  score {score:>3}  {'AI' if r.get('ai') else '  '}  {r.get('code', '')}")  # fmt: skip


def cli(argv):
    if argv[:1] == ["history"]:
        show_history(argv[1] if len(argv) > 1 else None)
        return
    for a in argv:
        if "=" not in a:
            sys.exit(__doc__)
        k, v = a.split("=", 1)
        os.environ[k] = v
    names = [c[0] for c in CASES]
    only = [x.strip() for x in os.environ.get("ONLY", "").split(",") if x.strip()]
    unknown = [x for x in only if x not in names]
    if unknown:
        sys.exit(f"ONLY: unknown {', '.join(unknown)} (cases: {', '.join(names)})")
    use_ai = os.environ.get("AI", "0") == "1"
    keep = os.environ.get("KEEP", "0") == "1"
    for k in (
        "ONLY",
        "AI",
        "KEEP",
    ):  # the bench's own settings must not reach the tools
        os.environ.pop(k, None)
    past = history()
    code = fingerprint()
    if "TMPDIR" not in os.environ:  # on the disk: /tmp is in memory, and small
        disk = pathlib.Path.home() / ".cache/prod/tmp"
        disk.mkdir(parents=True, exist_ok=True)
        os.environ["TMPDIR"], tempfile.tempdir = str(disk), None
    base = pathlib.Path(tempfile.mkdtemp(prefix="prod-bench-"))
    bad, rows = 0, []
    try:
        make_inputs(base)
        print(
            f"{'case':16} {'':5} {'time':>7} {'(last)':>8}  {'score':>5} {'(last)':>6}  note",
            flush=True,
        )
        for name, tool, folder, env in CASES:
            if only and name not in only:
                continue
            try:
                got = run_case(base, name, tool, folder, env, use_ai)
            except (OSError, ValueError, subprocess.SubprocessError) as e:
                got = {
                    "ok": False,
                    "seconds": 0.0,
                    "note": f"{type(e).__name__}: {e}"[:120],
                }
            row = {
                "time": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "case": name,
                "ai": use_ai,
                "code": code,
                **got,
            }
            # a partly AI score is compared with nothing and is no base for the next run
            prev = (
                None
                if row["ai"] == "partial"
                else last_of([r for r in past if r.get("ai") == row["ai"]], name)
            )
            mark = judge(row, prev)
            bad += mark == "FAIL" or "worse" in mark
            rows.append(row)
            last_t = f"({prev['seconds']:.0f}s)" if prev else ""
            last_s = (
                f"({prev['score']})" if prev and prev.get("score") is not None else ""
            )
            score = "-" if row.get("score") is None else row["score"]
            print(f"{name:16} {'ok   ' if row['ok'] else 'FAIL '} {row['seconds']:6.1f}s {last_t:>8}  "
                  f"{score:>5} {last_s:>6}  {mark or row.get('note', '')}", flush=True)  # fmt: skip
    finally:
        STORE.mkdir(parents=True, exist_ok=True)
        with open(STORE / "bench.jsonl", "a", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        if keep or bad:
            print(f"files and logs: {base}")
        else:
            shutil.rmtree(base, ignore_errors=True)
    print(
        f"{len(rows)} case(s), {bad} failed or worse; tools {code}"
        + (", AI scores" if use_ai else "")
    )
    if bad:
        sys.exit(1)
