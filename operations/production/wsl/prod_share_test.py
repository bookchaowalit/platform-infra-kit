"""The review link of prod-share, with a stand-in for rclone and a made-up store (standard library).

python3 operations/production/wsl/prod_share_test.py
"""

import contextlib
import importlib.machinery
import importlib.util
import io
import json
import pathlib
import re
import sys
import tempfile
import unittest
import urllib.parse
import uuid
from unittest import mock

HERE = pathlib.Path(__file__).parent
JOB = "cafe/poster/v002"
FILES = {
    "poster.png": 10,
    "clip.mp4": 20,
    "notes.txt": 5,
    "_job.log": 7,
    "frames/0001.png": 9,
}


def load():
    loader = importlib.machinery.SourceFileLoader(
        "prod_share", str(HERE / "prod-share")
    )
    module = importlib.util.module_from_spec(
        importlib.util.spec_from_loader("prod_share", loader)
    )
    with mock.patch.object(sys, "dont_write_bytecode", True):
        loader.exec_module(module)
    return module


class ShareTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = pathlib.Path(tmp.name)
        self.share = load()
        self.share.ENV_FILE = str(self.home / "store.env")
        self.share.SHARES = str(self.home / "shares.tsv")
        store = {"ENDPOINT": "https://r2.example.test"}
        store |= {k: uuid.uuid4().hex for k in ("ACCESS_KEY_ID", "SECRET_ACCESS_KEY")}
        pathlib.Path(self.share.ENV_FILE).write_text(
            "".join(f"RCLONE_CONFIG_R2ART_{k}={v}\n" for k, v in store.items())
        )
        self.links: list[tuple[str, str]] = []  # (how long, which file)
        self.page = ""

    def rclone(self, _env, *args: str) -> str:
        if args[0] == "lsf":
            return "".join(f"{path}\t{size}\n" for path, size in FILES.items())
        if args[0] == "link":
            self.links.append((args[2], args[3]))
            return f"https://r2.example.test/{len(self.links)}\n"
        self.assertEqual(args[0], "copyto")
        self.page = pathlib.Path(args[1]).read_text()
        self.assertEqual(args[2], f"r2art:{self.share.BUCKET}/{JOB}/_review.html")
        return ""

    def make(self, *args: str) -> None:
        with (
            mock.patch.object(self.share, "rclone", self.rclone),
            mock.patch.object(self.share, "audit"),
            mock.patch.object(sys, "argv", ["prod-share", *args]),
            mock.patch.dict("os.environ", {"HOME": str(self.home)}),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            self.share.main()

    def slots(self) -> list[dict]:
        found = re.search(r'id="cdata">(.*?)</script>', self.page)
        return json.loads(found.group(1))["slots"] if found else []

    def expiry(self) -> set[str]:
        urls = [url for slot in self.slots() for url in slot.values()]
        self.assertEqual(len(urls), 120)
        return {self.query(url)["X-Amz-Expires"][0] for url in urls}

    @staticmethod
    def query(url: str) -> dict[str, list[str]]:
        return urllib.parse.parse_qs(urllib.parse.urlparse(url).query)

    def test_every_link_ends_after_72_hours_unless_told(self) -> None:
        self.make(JOB)
        self.assertEqual({how_long for how_long, _ in self.links}, {"72h"})
        self.assertIn("links work for 72 h", self.page)
        self.assertEqual(self.expiry(), {str(72 * 3600)})

    def test_every_link_ends_after_the_hours_asked_for(self) -> None:
        for hours in (1, 168):
            self.links.clear()
            self.make(JOB, "--hours", str(hours))
            self.assertEqual({how_long for how_long, _ in self.links}, {f"{hours}h"})
            self.assertEqual(self.expiry(), {str(hours * 3600)})

    def test_more_than_seven_days_makes_no_link(self) -> None:
        for hours in ("169", "0", "-1"):
            with self.assertRaisesRegex(SystemExit, "must be 1-168"):
                self.make(JOB, f"--hours={hours}")
        self.assertEqual((self.links, self.page), ([], ""))

    def test_only_the_files_of_the_job_are_linked(self) -> None:
        self.make(JOB)
        folder = f"{self.share.BUCKET}/{JOB}"
        self.assertEqual(
            {path.removeprefix(f"r2art:{folder}/") for _, path in self.links},
            {"poster.png", "clip.mp4", "notes.txt", "_review.html"},
        )
        for number, slot in enumerate(self.slots(), 1):
            for url in slot.values():
                self.assertEqual(
                    urllib.parse.urlparse(url).path,
                    f"/{folder}/_comments/{number:03d}.json",
                )
            self.assertEqual(
                self.query(slot["put"])["X-Amz-SignedHeaders"],
                ["content-length;content-type;host;if-none-match"],
            )

    def test_a_page_without_comments_gives_nowhere_to_write(self) -> None:
        self.make(JOB, "--no-comments")
        self.assertEqual(self.slots(), [])
        self.assertNotIn("X-Amz-", self.page)
        self.assertNotIn('id="cform"', self.page)
        self.assertFalse(pathlib.Path(self.share.SHARES).exists())


if __name__ == "__main__":
    unittest.main()
