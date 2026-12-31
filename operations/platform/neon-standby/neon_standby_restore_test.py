#!/usr/bin/env python3
"""The restore into the standby with stand-ins for age, pg_restore and psql: python3 neon_standby_restore_test.py

The stand-in psql writes down every statement it is sent and in which database, so the tests see the order of
the steps. It runs no SQL: the nightly run on the real server is what proves that part.
"""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

RESTORE = Path(__file__).with_name("neon-standby-restore.sh")
BIN = {
    "runuser": '#!/bin/bash\nshift 4  # -u postgres -- /usr/bin/psql\nexec psql "$@"\n',
    "psql": """#!/bin/bash
file=""
for a in "$@"; do case "$a" in --file=*) file="${a#--file=}" ;; esac; done
printf '== %s\\n%s\\n' "$*" "$(cat ${file:+"$file"})" >> "$FAKE/sql"
""",
    "age": """#!/bin/bash
while [ $# -gt 1 ]; do [ "$1" = --output ] && out="$2"; shift; done
cp "$1" "$out"
""",
    "pg_restore": """#!/bin/bash
for a in "$@"; do case "$a" in
  --list) echo "1; 1 1 TABLE public orders shop"; exit ;;
  --file=*) echo "-- made-up dump" > "${a#--file=}" ;;
esac; done
""",
    "chown": "#!/bin/bash\n",
}
# Only what the restore takes from platform-db-backup's lib.sh; the row counts come from $FAKE/counted.
LIB = """
valid_manifest() { [ -s "$1" ]; }
classify_dump_error() { echo made-up; }
strip_pg_preamble_setting() { :; }
strip_neon_column_options() { :; }
ensure_policy_roles() { echo "ensured role reader"; }
pg_table_counts() { cat "$FAKE/counted"; }
"""


class RestoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="standby-restore-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        for name in ("bin", "conf", "inbox/shop", "state"):
            (self.root / name).mkdir(parents=True)
        for name, text in BIN.items():
            (self.root / "bin" / name).write_text(text)
            (self.root / "bin" / name).chmod(0o755)
        (self.root / "lib.sh").write_text(LIB)
        (self.root / "conf/age-identity").write_text("made up")
        (self.root / "sql").write_text("")
        text = RESTORE.read_text()
        for path, ours in (
            ("/usr/local/lib/neon-standby/lib.sh", "lib.sh"),
            ("/var/lib/neon-standby/state", "state"),
            ("/etc/neon-standby", "conf"),
        ):
            self.assertIn(path, text)
            text = text.replace(path, str(self.root / ours))
        (self.root / "restore.sh").write_text(text)
        manifest = "orders\t3\nusers\t2\n"
        (self.root / "counted").write_text(manifest)
        for name, content in (
            ("dump.name", "shop.dump.age"),
            ("dump.age", "dump"),
            ("manifest.tsv.age", manifest),
        ):
            (self.root / "inbox/shop" / name).write_text(content)

    def restore(self) -> tuple[int, str, str]:
        run = subprocess.run(
            ["bash", str(self.root / "restore.sh")],
            env={
                "PATH": f"{self.root / 'bin'}:{os.environ['PATH']}",
                "FAKE": str(self.root),
                "INBOX": str(self.root / "inbox"),
            },
            capture_output=True,
            text=True,
            check=False,
        )
        return (
            run.returncode,
            (self.root / "sql").read_text(),
            run.stdout + run.stderr,
        )

    def test_the_new_copy_is_checked_beside_the_old_one_before_the_swap(self) -> None:
        code, sql, out = self.restore()
        self.assertEqual(code, 0, out)
        self.assertIn("2 tables, 5 rows match the manifest", out)
        steps = [
            "--dbname=postgres --set db=shop__new --set owner=shop_owner",
            "CREATE DATABASE %I OWNER %I",
            "--dbname=shop__new --single-transaction",
            "--dbname=postgres --set db=shop --set new=shop__new --set old=shop__old",
            "ALTER DATABASE %I RENAME TO %I",
        ]
        places = [sql.find(step) for step in steps]
        self.assertNotIn(-1, places, sql)
        self.assertEqual(places, sorted(places))
        self.assertNotIn("--dbname=shop ", sql)  # nothing goes into the one in use
        self.assertTrue((self.root / "state/shop.json").exists())

    def test_other_row_counts_keep_the_old_database_and_fail_the_run(self) -> None:
        (self.root / "counted").write_text("orders\t2\nusers\t2\n")
        code, sql, out = self.restore()
        self.assertEqual(code, 1)
        self.assertIn("FAIL shop: row counts differ from the manifest", out)
        self.assertNotIn("RENAME", sql)
        self.assertNotIn("--set db=shop ", sql)
        self.assertIn("--set db=shop__new\n", sql)  # only the copy is dropped
        self.assertFalse((self.root / "state/shop.json").exists())

    def test_a_standby_that_apps_use_is_not_touched(self) -> None:
        (self.root / "conf/promoted").write_text("")
        code, sql, out = self.restore()
        self.assertEqual((code, sql), (3, ""))
        self.assertIn("refusing to refresh it", out)
        self.assertTrue((self.root / "inbox/shop/dump.age").exists())

    def test_only_the_databases_own_roles_may_connect(self) -> None:
        _, sql, _ = self.restore()
        revoke = sql.find("REVOKE ALL ON DATABASE %I FROM PUBLIC")
        self.assertGreater(revoke, 0)
        self.assertLess(revoke, sql.find("--single-transaction"))
        self.assertEqual(
            [x for x in sql.splitlines() if x.startswith("GRANT CONNECT")],
            [
                'GRANT CONNECT, TEMPORARY ON DATABASE "shop__new" TO "shop_owner", "shop_app";'
            ],
        )


if __name__ == "__main__":
    unittest.main()
