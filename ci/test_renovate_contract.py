#!/usr/bin/env python3
"""Tests for the scope of the ONN-23 AC-4 check in ci/renovate_contract.py.

Run them from the repository root:

    python3 ci/test_renovate_contract.py

The ci-contract job reaches them through ci/ci_contract.py.

AC-4 reads "nothing under .github/ changes along with it": it is a property of
a change to renovate.json, not of every pull request. These tests pin that
scope, so the check cannot grow back into a blanket ban on .github/ (ONN-600).

  ONN-600 AC-1  When a pull request changes renovate.json, the check shall
                report every file it changes under .github/.
  ONN-600 AC-2  Where a pull request does not change renovate.json, the check
                shall not apply: .github/ there is the board's through
                CODEOWNERS.
"""

import unittest

from renovate_contract import ac4_applies, changed_under_github


class Ac4Scope(unittest.TestCase):
    """ONN-600 AC-1: renovate.json plus .github/ in one change is the failure."""

    def test_ac1_renovate_change_is_in_scope(self):
        changed = ["renovate.json"]
        self.assertTrue(ac4_applies(changed))
        self.assertEqual(changed_under_github(changed), [])

    def test_ac1_renovate_change_reports_every_github_file(self):
        changed = [
            "README.md",
            "renovate.json",
            ".github/workflows/ci.yml",
            ".github/CODEOWNERS",
        ]
        self.assertTrue(ac4_applies(changed))
        self.assertEqual(
            changed_under_github(changed),
            [".github/workflows/ci.yml", ".github/CODEOWNERS"],
        )

    def test_ac2_workflow_only_change_is_out_of_scope(self):
        # The case this repository ran into: a Renovate bump of
        # actions/checkout touches the workflow and nothing else.
        changed = [".github/workflows/ci.yml"]
        self.assertFalse(ac4_applies(changed))

    def test_ac2_change_without_renovate_json_is_out_of_scope(self):
        changed = ["exercises/exercise-6/index.html", ".github/CODEOWNERS"]
        self.assertFalse(ac4_applies(changed))

    def test_ac2_a_file_merely_named_like_it_is_not_renovate_json(self):
        changed = ["ci/renovate_contract.py", "docs/renovate.json"]
        self.assertFalse(ac4_applies(changed))


if __name__ == "__main__":
    unittest.main()
