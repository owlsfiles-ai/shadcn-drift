"""Overlap/convergence regression tests (2026-12-29 red-team round).

Defect: classify() matched overlapping local/upstream blocks greedily,
one-to-one, and called the pair "converged" when only the *changed*
lines were equal -- even when the two sides' resulting text over the
whole overlapped baseline span differed (e.g. upstream also deleted an
adjacent line local kept). That is a false clean: summary said
converged / no action while an upstream deletion was missed, and
--fail-on-actionable exited 0. The same greedy matching also
double-counted one overlapped region as conflict + missed_upstream.

Run: python3 -m unittest discover -s tests -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import drift  # noqa: E402


class ConvergedRequiresSameResultTests(unittest.TestCase):
    def test_upstream_extra_adjacent_deletion_is_not_converged(self):
        # Both sides rewrite line 1 identically, but upstream also
        # deletes line 2 (contiguous, so one upstream block) while
        # local keeps it. Final texts differ: not converged.
        changes = drift.classify(["a", "b", "c"], ["X", "b", "c"], ["X", "c"])
        self.assertEqual([c.kind for c in changes], ["conflict"])

    def test_local_extra_adjacent_deletion_is_not_converged(self):
        changes = drift.classify(["a", "b", "c"], ["X", "c"], ["X", "b", "c"])
        self.assertEqual([c.kind for c in changes], ["conflict"])

    def test_realistic_spread_removal_is_not_converged(self):
        # Both add the same aria-label; upstream additionally drops the
        # {...props} spread on the next line, local keeps it.
        base = ["<button", "  {...props}", '  className="px-4"', ">"]
        local = ["<button aria-label={label}", "  {...props}",
                 '  className="px-4"', ">"]
        upstream = ["<button aria-label={label}", '  className="px-4"', ">"]
        changes = drift.classify(base, local, upstream)
        self.assertEqual([c.kind for c in changes], ["conflict"])
        # The report must show what each side actually ends up with,
        # including the kept/dropped spread line.
        self.assertIn("  {...props}", changes[0].local_lines)
        self.assertNotIn("  {...props}", changes[0].upstream_lines)

    def test_insert_vs_replace_adjacent_line_is_not_converged(self):
        # Local inserts X and keeps b; upstream replaces b with X.
        changes = drift.classify(["a", "b"], ["a", "X", "b"], ["a", "X"])
        self.assertEqual([c.kind for c in changes], ["conflict"])

    def test_true_convergence_still_converged(self):
        # Both sides make the identical change including the deletion.
        changes = drift.classify(["a", "b", "c"], ["X", "c"], ["X", "c"])
        self.assertEqual([c.kind for c in changes], ["converged"])

    def test_one_local_block_overlapping_two_upstream_blocks(self):
        # One overlapped region must be one conflict, not a conflict
        # plus a phantom missed_upstream for its second half.
        changes = drift.classify(["a", "x", "b"], ["M"], ["A", "x", "B"])
        self.assertEqual([c.kind for c in changes], ["conflict"])

    def test_adjacent_independent_edits_stay_separate(self):
        # Grouping must not merge neighbouring but non-overlapping
        # one-line edits into a single change.
        changes = drift.classify(
            ["a", "b"], ["A", "b2"], ["A2", "b"])
        self.assertEqual([c.kind for c in changes],
                         ["conflict", "intentional_local"])


if __name__ == "__main__":
    unittest.main()
