"""Plan-only staging must restore the backend file if OpenTofu exits early."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

IAC = Path(__file__).resolve().parents[2] / "platform" / "iac"


class ScaffoldPlanTest(unittest.TestCase):
    def test_restores_real_backend_on_success_or_provider_command_failure(self) -> None:
        for fail_on in ("", "init", "validate", "plan"):
            with (
                self.subTest(fail_on=fail_on),
                tempfile.TemporaryDirectory() as raw_root,
            ):
                root = Path(raw_root)
                copy = root / "iac"
                shutil.copytree(IAC, copy)
                staging = copy / "envs/staging/fsn1"
                backend = staging / "backend.tf"
                original = b'# synthetic remote backend marker\nterraform { backend "s3" {} }\n'
                backend.write_bytes(original)
                private_bin = root / "bin"
                private_bin.mkdir()
                tofu = private_bin / "tofu"
                tofu.write_text(
                    "#!/usr/bin/env bash\n"
                    "set -eu\n"
                    'if [[ "$1" != fmt ]]; then test ! -e backend.tf; fi\n'
                    'if [[ "$1" == "${FAIL_ON}" ]]; then exit 23; fi\n'
                    'if [[ "$1" == plan ]]; then\n'
                    '  test "$3" == -var=provision=false\n'
                    '  test "$4" == "-out=$TMPDIR/solo-staging-fsn1.tfplan"\n'
                    "fi\n",
                    encoding="utf-8",
                )
                tofu.chmod(0o700)
                env = {
                    "PATH": os.defpath,
                    "HOME": str(root),
                    "TMPDIR": str(root),
                    "XDG_BIN_HOME": str(private_bin),
                    "FAIL_ON": fail_on,
                }
                completed = subprocess.run(
                    ["bash", str(copy / "scripts/plan-staging.sh")],
                    env=env,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertTrue(backend.is_file(), "backend.tf remained hidden")
                self.assertEqual(backend.read_bytes(), original)
                self.assertFalse((staging / "backend.tf.provision-hidden").exists())
                self.assertEqual(
                    completed.returncode, 23 if fail_on else 0, completed.stderr
                )


if __name__ == "__main__":
    unittest.main()
