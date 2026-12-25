"""Expanded realistic tests (2026-12-25 user-value upgrade).

Run: python3 -m unittest discover -s tests -v
"""
import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import drift  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8").splitlines()


class NormalizationTests(unittest.TestCase):
    def test_reformat_only_is_not_drift(self):
        base = read("samples/baseline/icon-button.tsx")
        reformatted = [l.replace('"', "'").rstrip(";") for l in base]
        reformatted = [l.replace(
            "inline-flex items-center justify-center rounded-md",
            "rounded-md justify-center items-center inline-flex")
            for l in reformatted]
        # Before the upgrade this produced 7 false intentional_local.
        self.assertEqual(drift.classify(base, reformatted, base), [])
        self.assertGreater(
            len(drift.classify(base, reformatted, base, normalize=False)), 5)

    def test_import_swap_and_blank_lines_are_not_drift(self):
        base = ['import { a } from "a";', 'import { b } from "b";',
                "", "export const x = 1;"]
        local = ["import { b } from 'b'", "import { a } from 'a'",
                 "export const x = 1", "", ""]
        self.assertEqual(drift.classify(base, local, base), [])

    def test_line_reflow_is_not_drift(self):
        base = ["return cn(base, variant, size, className);"]
        local = ["return cn(", "  base,", "  variant,", "  size,",
                 "  className", ")"]
        self.assertEqual(drift.classify(base, local, base), [])

    def test_arbitrary_variant_class_order_is_not_drift(self):
        base = ['"[&_svg]:pointer-events-none [&_svg]:size-4",']
        local = ["'[&_svg]:size-4 [&_svg]:pointer-events-none'"]
        self.assertEqual(drift.classify(base, local, base), [])

    def test_text_string_word_order_is_still_a_change(self):
        # Normalization must not mask meaning: only class-like strings
        # get token-sorted, plain text does not.
        base = ['<button aria-label="Delete item">']
        local = ["<button aria-label='item Delete'>"]
        changes = drift.classify(base, local, base)
        self.assertEqual([c.kind for c in changes], ["intentional_local"])

    def test_semantic_class_change_still_detected(self):
        base = ['"bg-zinc-900 text-white px-4",']
        local = ["'px-4 text-white bg-emerald-700'"]
        changes = drift.classify(base, local, base)
        self.assertEqual([c.kind for c in changes], ["intentional_local"])


class RealisticFixtureTests(unittest.TestCase):
    """109-line component, known baseline, ground truth declared in
    samples-realistic/GROUND-TRUTH.md: intentional=2, missed=2,
    conflict=1, despite a full reformat of the local copy."""

    def setUp(self):
        self.base = read("samples-realistic/baseline/button.tsx")
        self.local = read("samples-realistic/local/button.tsx")
        self.up = read("samples-realistic/upstream/button.tsx")

    def test_ground_truth_exactly(self):
        report = drift.analyse(self.base, self.local, self.up)
        self.assertEqual(report["summary"], {
            "intentional_local": 2, "missed_upstream": 2, "conflict": 1})

    def test_raw_noise_is_measured_not_claimed(self):
        raw = drift.analyse(self.base, self.local, self.up, normalize=False)
        self.assertGreaterEqual(sum(raw["summary"].values()), 30)

    def test_missed_focus_ring_also_flags_a11y(self):
        report = drift.analyse(self.base, self.local, self.up)
        self.assertEqual([f["rule"] for f in report["a11y_findings"]],
                         ["A11Y002"])
        self.assertTrue(any("فائت" in a for a in report["action_first"]))


class CandidateInferenceTests(unittest.TestCase):
    def test_picks_true_baseline_release(self):
        local = read("samples-realistic/local/button.tsx")
        candidates = {
            "v1.tsx": read("samples-realistic/baseline/button.tsx"),
            "v2.tsx": read("samples-realistic/upstream/button.tsx"),
            "other.tsx": ["export const unrelated = true;"] * 20,
        }
        inferred = drift.infer_baseline_from_candidates(local, candidates)
        self.assertTrue(inferred["accepted"])
        self.assertEqual(inferred["candidate"], "v1.tsx")
        self.assertIn(inferred["confidence"], ("high", "medium"))

    def test_refuses_when_nothing_is_close(self):
        local = read("samples/local/icon-button.tsx")
        candidates = {"x.tsx": ["completely", "different", "file"] * 10}
        inferred = drift.infer_baseline_from_candidates(local, candidates)
        self.assertFalse(inferred["accepted"])


def _git(repo: Path, *args: str) -> None:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    subprocess.run(["git", "-C", str(repo), *args], check=True,
                   capture_output=True, env=env)


class GitInferenceTests(unittest.TestCase):
    def test_pristine_first_commit_is_recovered(self):
        base = read("samples-realistic/baseline/button.tsx")
        up = read("samples-realistic/upstream/button.tsx")
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _git(repo, "init", "-q")
            target = repo / "button.tsx"
            target.write_text("\n".join(base) + "\n")
            _git(repo, "add", ".")
            _git(repo, "commit", "-qm", "feat: add button component")
            local = [l.replace("bg-zinc-900", "bg-emerald-700") for l in base]
            target.write_text("\n".join(local) + "\n")
            _git(repo, "commit", "-qam", "brand colour")
            inferred = drift.infer_baseline_from_git(target, up)
            self.assertTrue(inferred["accepted"], inferred)
            self.assertEqual(inferred["subject"],
                             "feat: add button component")
            report = drift.analyse(inferred["lines"], local, up,
                                   baseline_meta=inferred)
            self.assertEqual(report["summary"].get("intentional_local"), 1)
            # focus ring + data-slot + px change: local touched none.
            self.assertEqual(report["summary"].get("missed_upstream"), 3)
            self.assertEqual(report["baseline_meta"]["source"], "git")

    def test_customized_first_commit_lowers_confidence(self):
        base = read("samples/baseline/icon-button.tsx")
        up = read("samples/upstream/icon-button.tsx")
        tweaked = [l.replace("bg-zinc-900", "bg-emerald-700")
                   .replace("px-4", "px-5").replace("rounded-md", "rounded-full")
                   for l in base]
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _git(repo, "init", "-q")
            target = repo / "icon-button.tsx"
            target.write_text("\n".join(tweaked) + "\n")
            _git(repo, "add", ".")
            _git(repo, "commit", "-qm", "add customized button")
            inferred = drift.infer_baseline_from_git(target, up)
            # Either refused or accepted without high confidence: the
            # tool must not present a tweaked first commit as certain.
            if inferred["accepted"]:
                self.assertNotEqual(inferred["confidence"], "high")
                self.assertIn("أول commit", inferred["detail"])

    def test_not_a_repo_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "button.tsx"
            target.write_text("export const x = 1;\n")
            inferred = drift.infer_baseline_from_git(target, ["x"])
            self.assertFalse(inferred["accepted"])


class DegradedModeTests(unittest.TestCase):
    def test_two_way_never_invents_classification(self):
        report = drift.analyse_two_way(
            read("samples/local/icon-button.tsx"),
            read("samples/upstream/icon-button.tsx"))
        self.assertEqual(report["mode"], "two_way_degraded")
        self.assertEqual(set(report["summary"]),
                         {"differs_unknown_origin"})
        self.assertEqual(report["baseline_meta"]["confidence"], "none")
        md = drift.render_markdown(report, "x")
        self.assertIn("متدهور", md)


class A11yFalsePositiveTests(unittest.TestCase):
    def test_multiline_props_and_spread(self):
        lines = ['<button', '  {...props}', '  className="outline-none"',
                 '>', '  <TrashIcon />', '</button>',
                 '<input', '  id="email"', '  type="text"', '/>',
                 '<img', '  src="x.png"', '  alt="cat"', '/>']
        # Before the upgrade: A11Y001/005/003 false alarms + true A11Y002.
        self.assertEqual([f.rule for f in drift.check_a11y(lines)],
                         ["A11Y002"])

    def test_focus_ring_in_next_class_entry(self):
        lines = ['className={[', '  "outline-none",',
                 '  "focus-visible:ring-2",', '].join(" ")}']
        self.assertEqual(drift.check_a11y(lines), [])

    def test_multiline_clickable_div_still_caught(self):
        lines = ['<div', '  onClick={go}', '>open</div>']
        self.assertEqual([f.rule for f in drift.check_a11y(lines)],
                         ["A11Y004"])


class DirectoryAndCliTests(unittest.TestCase):
    def test_directory_mode_aggregates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("baseline", "local", "upstream"):
                (root / name).mkdir()
                for f in ("button.tsx",):
                    (root / name / f).write_text(
                        (ROOT / f"samples-realistic/{name}/{f}")
                        .read_text(encoding="utf-8"))
            (root / "local" / "extra.tsx").write_text("export const e = 1;\n")
            report = drift.analyse_directory(root / "local",
                                             root / "upstream",
                                             root / "baseline")
            self.assertEqual(report["files_compared"], 1)
            self.assertEqual(report["aggregate_summary"], {
                "intentional_local": 2, "missed_upstream": 2, "conflict": 1})
            self.assertEqual(report["only_local"], ["extra.tsx"])

    def test_cli_fail_on_actionable(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = drift.main([
                "--baseline", str(ROOT / "samples/baseline/icon-button.tsx"),
                "--local", str(ROOT / "samples/local/icon-button.tsx"),
                "--upstream", str(ROOT / "samples/upstream/icon-button.tsx"),
                "--fail-on-actionable"])
        self.assertEqual(code, 1)
        self.assertIn("ابدأ من هنا", out.getvalue())


if __name__ == "__main__":
    unittest.main()
