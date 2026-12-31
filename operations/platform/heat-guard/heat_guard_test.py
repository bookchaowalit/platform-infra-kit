import os
import tempfile
import unittest
from pathlib import Path

import heat_guard as g


class Release(unittest.TestCase):
    def test_holds_until_time_and_cool(self):
        self.assertFalse(g.should_release(200, 0, 0, 40))
        self.assertFalse(g.should_release(300, 0, 0, 75))
        self.assertTrue(g.should_release(300, 0, 0, 55))
        self.assertFalse(g.should_release(300, 0, 200, 55))  # a second warning extends it
        self.assertTrue(g.should_release(480, 0, 470, 90))  # never past the limit

    def test_only_undoes_its_own_pause(self):
        with tempfile.TemporaryDirectory() as d:
            g.STATE = Path(d)
            calls = Path(d) / "calls"
            fake = Path(d) / "docker"
            fake.write_text(f'#!/bin/sh\necho "$@" >> {calls}\n')
            os.chmod(fake, 0o755)
            g.DOCKER = str(fake)
            g.release()
            self.assertFalse(calls.exists())
            (g.STATE / "paused").touch()
            g.release()
            self.assertEqual(calls.read_text().strip(), f"unpause {g.CONTAINER}")
            self.assertFalse((g.STATE / "paused").exists())


if __name__ == "__main__":
    unittest.main()
