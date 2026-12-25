"""Light stdlib tests: python3 -m unittest discover -s tests -v"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import drift  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8").splitlines()


class ClassifyTests(unittest.TestCase):
    def test_sample_has_all_three_kinds(self):
        report = drift.analyse(
            read("samples/baseline/icon-button.tsx"),
            read("samples/local/icon-button.tsx"),
            read("samples/upstream/icon-button.tsx"))
        self.assertEqual(report["summary"], {
            "intentional_local": 1,   # brand colour bg-emerald-700
            "conflict": 1,            # padding changed on both sides
            "missed_upstream": 1,     # focus-visible ring upstream only
        })

    def test_identical_files_no_drift(self):
        lines = ["a", "b", "c"]
        self.assertEqual(drift.classify(lines, lines, lines), [])

    def test_converged_change_is_not_conflict(self):
        changes = drift.classify(["a", "b"], ["a", "B"], ["a", "B"])
        self.assertEqual([c.kind for c in changes], ["converged"])

    def test_local_only_insertion(self):
        changes = drift.classify(["a", "c"], ["a", "b", "c"], ["a", "c"])
        self.assertEqual([c.kind for c in changes], ["intentional_local"])
        self.assertEqual(changes[0].local_lines, ["b"])

    def test_upstream_only_insertion_is_missed(self):
        changes = drift.classify(["a", "c"], ["a", "c"], ["a", "b", "c"])
        self.assertEqual([c.kind for c in changes], ["missed_upstream"])

    def test_both_insert_different_at_same_point_conflicts(self):
        changes = drift.classify(["a", "c"], ["a", "x", "c"], ["a", "y", "c"])
        self.assertEqual([c.kind for c in changes], ["conflict"])


class A11yTests(unittest.TestCase):
    def test_sample_findings(self):
        findings = drift.check_a11y(read("samples/local/icon-button.tsx"))
        self.assertEqual([f.rule for f in findings],
                         ["A11Y001", "A11Y002"])

    def test_labelled_button_with_focus_ring_is_clean(self):
        lines = [
            '<button aria-label="Delete item"',
            '  className="outline-none focus-visible:ring-2">',
            "  <TrashIcon />",
            "</button>",
        ]
        self.assertEqual(drift.check_a11y(lines), [])

    def test_text_button_is_not_icon_only(self):
        lines = ["<button>", "  <TrashIcon /> Delete", "</button>"]
        rules = [f.rule for f in drift.check_a11y(lines)]
        self.assertNotIn("A11Y001", rules)

    def test_img_div_input_rules(self):
        lines = [
            '<img src="x.png" />',
            "<div onClick={go}>open</div>",
            '<input type="text" />',
            '<input type="hidden" />',
            '<img src="y.png" alt="" />',
        ]
        self.assertEqual([f.rule for f in drift.check_a11y(lines)],
                         ["A11Y003", "A11Y004", "A11Y005"])

    def test_patch_is_reviewable_and_marks_todo(self):
        local = read("samples/local/icon-button.tsx")
        patch = drift.propose_patch(local, drift.check_a11y(local))
        self.assertIn("focus-visible:ring-2", patch)
        # Accessible name must be human-written: placeholder, not a guess.
        self.assertIn('aria-label="TODO: describe this action"', patch)
        self.assertIn("review required", patch)

    def test_no_findings_no_patch(self):
        self.assertEqual(drift.propose_patch(["<p>hi</p>"], []), "")


if __name__ == "__main__":
    unittest.main()
