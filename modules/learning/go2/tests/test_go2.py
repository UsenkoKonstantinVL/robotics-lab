from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import go2  # noqa: E402


class Go2WorkflowTest(unittest.TestCase):
    """Exercise the launcher against a real Git checkout without ML dependencies."""

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="go2 workflow ")
        self.addCleanup(self.temporary.cleanup)
        self.workspace = Path(self.temporary.name)
        self.source = self.workspace / "upstream"
        scripts = self.source / "scripts"
        scripts.mkdir(parents=True)
        recorder = (
            "import json, os, sys\n"
            "from pathlib import Path\n"
            "(Path(__file__).resolve().parents[2] / 'invocation.json').write_text(\n"
            "    json.dumps({'args': sys.argv[1:], 'cwd': os.getcwd(),\n"
            "                'pythonpath': os.environ['PYTHONPATH']}))\n"
        )
        for name in ("train.py", "play.py"):
            (scripts / name).write_text(recorder)
        self.git("init", "-q")
        self.git("add", "scripts")
        self.git("-c", "user.name=Go2 Test", "-c", "user.email=test@example.invalid",
                 "-c", "commit.gpgsign=false", "commit", "-qm", "fixture")
        revision = self.git("rev-parse", "HEAD").strip()
        configuration = dict(go2.UPSTREAM, revision=revision)
        self.pins = patch.object(go2, "UPSTREAM", configuration)
        self.pins.start()
        self.addCleanup(self.pins.stop)
        binaries = self.workspace / "venv" / "bin"
        binaries.mkdir(parents=True)
        (binaries / "python").symlink_to(sys.executable)

    def git(self, *arguments: str) -> str:
        return subprocess.run(
            ["git", "-C", str(self.source), *arguments],
            check=True, capture_output=True, text=True,
        ).stdout

    def invoke(self, *arguments: str) -> int:
        return go2.main(["--workspace", str(self.workspace), *arguments])

    def invocation(self) -> dict:
        return json.loads((self.workspace / "invocation.json").read_text())

    def test_smoke_uses_go2_and_bounded_training(self) -> None:
        self.assertEqual(self.invoke("smoke"), 0)
        invocation = self.invocation()
        self.assertEqual(invocation["args"][0], "Unitree-GO2-Flat")
        self.assertIn("--agent.max-iterations", invocation["args"])
        self.assertEqual(invocation["args"][invocation["args"].index(
            "--agent.max-iterations") + 1], "2")
        self.assertEqual(invocation["cwd"], str(self.source))
        self.assertEqual(invocation["pythonpath"], str(self.source))

    def test_passthrough_preserves_argument_boundaries(self) -> None:
        extra = ["--agent.run-name", "run with spaces", "--gpu-ids", "[0, 1]"]
        self.assertEqual(self.invoke("train", "--", *extra), 0)
        self.assertEqual(self.invocation()["args"][-len(extra):], extra)

    def test_play_resolves_checkpoint_before_changing_directory(self) -> None:
        checkpoint = self.workspace / "model with spaces.pt"
        checkpoint.touch()
        self.assertEqual(self.invoke("play", "--checkpoint", str(checkpoint),
                                     "--", "--device", "cpu"), 0)
        arguments = self.invocation()["args"]
        self.assertEqual(arguments[arguments.index("--checkpoint-file") + 1],
                         str(checkpoint))
        self.assertEqual(arguments[-2:], ["--device", "cpu"])

    def test_missing_checkpoint_does_not_start_playback(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            status = self.invoke("play", "--checkpoint", str(self.workspace / "missing.pt"))
        self.assertEqual(status, 1)
        self.assertIn("existing model_*.pt", errors.getvalue())
        self.assertFalse((self.workspace / "invocation.json").exists())

    def test_modified_upstream_is_rejected(self) -> None:
        (self.source / "scripts" / "train.py").write_text("raise RuntimeError('modified')")
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            status = self.invoke("train")
        self.assertEqual(status, 1)
        self.assertIn("tracked changes", errors.getvalue())

    def test_wrong_revision_is_rejected(self) -> None:
        with patch.dict(go2.UPSTREAM, revision="0" * 40):
            with contextlib.redirect_stderr(io.StringIO()) as errors:
                status = self.invoke("train")
        self.assertEqual(status, 1)
        self.assertIn("revision mismatch", errors.getvalue())

    def test_missing_environment_explains_setup(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            status = go2.main(["--workspace", str(self.workspace / "new"), "doctor"])
        self.assertEqual(status, 1)
        self.assertIn("run setup first", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
