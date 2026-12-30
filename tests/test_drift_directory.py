import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import drift


class DirectoryModeTests(unittest.TestCase):
    def _tree(self, td, local="const a = 1\n", upstream="const a = 2\n"):
        root = Path(td)
        for side, text in (("baseline", "const a = 1\n"),
                           ("local", local), ("upstream", upstream)):
            (root / side).mkdir()
            (root / side / "a.tsx").write_text(text)
            (root / side / "icon.png").write_bytes(b"\x89PNG\xff\xfe\x00")
        return root

    def test_binary_file_skipped_by_name_not_crash(self):
        with tempfile.TemporaryDirectory() as td:
            root = self._tree(td)
            report = drift.analyse_directory(root / "local",
                                             root / "upstream",
                                             root / "baseline")
        self.assertEqual(report["files_compared"], 1)
        self.assertEqual([s["file"] for s in report["skipped"]],
                         ["icon.png"])
        self.assertIn("UnicodeDecodeError",
                      report["skipped"][0]["reason"])

    def test_cli_fail_on_actionable_directory_mode(self):
        with tempfile.TemporaryDirectory() as td:
            root = self._tree(td)
            argv = ["--local-dir", str(root / "local"),
                    "--upstream-dir", str(root / "upstream"),
                    "--baseline-dir", str(root / "baseline")]
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(drift.main(argv), 0)
                code = drift.main(argv + ["--fail-on-actionable"])
            self.assertEqual(code, 1)  # missed_upstream present

    def test_cli_fail_on_actionable_clean_directory_stays_zero(self):
        with tempfile.TemporaryDirectory() as td:
            root = self._tree(td, upstream="const a = 1\n")
            argv = ["--local-dir", str(root / "local"),
                    "--upstream-dir", str(root / "upstream"),
                    "--baseline-dir", str(root / "baseline"),
                    "--fail-on-actionable"]
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(drift.main(argv), 0)


if __name__ == "__main__":
    unittest.main()


class DirectoryRedTeamTests(unittest.TestCase):
    def _run(self, argv):
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            return drift.main(argv)

    def test_skipped_binary_that_differs_fails_ci_identical_does_not(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for side in ("local", "upstream"):
                (root / side).mkdir()
                (root / side / "icon.png").write_bytes(b"\x89PNG\xff\x01")
            argv = ["--local-dir", str(root / "local"),
                    "--upstream-dir", str(root / "upstream"),
                    "--fail-on-actionable"]
            self.assertEqual(self._run(argv), 0)
            (root / "upstream/icon.png").write_bytes(b"\x89PNG\xff\x02")
            self.assertEqual(self._run(argv), 1)

    def test_missing_directory_is_input_error_not_green(self):
        self.assertEqual(self._run(
            ["--local-dir", "/nonexistent/a",
             "--upstream-dir", "/nonexistent/b",
             "--fail-on-actionable"]), 2)

    def test_two_way_unknown_diff_fails_ci(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for side, text in (("local", "const a = 1\n"),
                               ("upstream", "const a = 2\n")):
                (root / side).mkdir()
                (root / side / "a.tsx").write_text(text)
            self.assertEqual(self._run(
                ["--local-dir", str(root / "local"),
                 "--upstream-dir", str(root / "upstream"),
                 "--fail-on-actionable"]), 1)

    def test_only_upstream_file_fails_ci(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "local").mkdir()
            (root / "upstream").mkdir()
            (root / "upstream/new.tsx").write_text("export const n = 1\n")
            self.assertEqual(self._run(
                ["--local-dir", str(root / "local"),
                 "--upstream-dir", str(root / "upstream"),
                 "--fail-on-actionable"]), 1)

    def test_symlinked_subdir_compared(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for side, text in (("local", "const a = 1\n"),
                               ("upstream", "const a = 2\n")):
                real = root / f"real-{side}"
                real.mkdir()
                (real / "a.tsx").write_text(text)
                (root / side).mkdir()
                (root / side / "sub").symlink_to(
                    real, target_is_directory=True)
            report = drift.analyse_directory(root / "local",
                                             root / "upstream")
            self.assertEqual(report["files_compared"], 1)
